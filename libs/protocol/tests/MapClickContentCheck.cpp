#include "domain/MapClickContent.h"
#include "protocol/BasicCodec.h"

#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {
using namespace rm27::domain;
using namespace rm27::protocol;
using Style = MapClickStyleIssue;
using Target = MapClickTargetIssue;

void check(bool ok, const std::string &reason)
{
    if (!ok) throw std::runtime_error(reason);
}

// §2.2.18. A field can be present on the wire yet irrelevant to the active mode.
void wire(std::optional<Team> team, const QByteArray &hex, std::optional<Style> style, std::optional<Target> target)
{
    const auto bytes = QByteArray::fromHex(hex);
    const auto decoded = decodeMapClickCmd(bytes);
    check(decoded.command && decoded.error.isEmpty(), "cannot decode " + hex.toStdString());
    check(mapClickStyleProblem(*decoded.command) == style, "wrong style for " + hex.toStdString());
    check(mapClickTargetProblem(*decoded.command, team) == target, "wrong target for " + hex.toStdString());
    const auto encoded = encodeMapClickCmd(*decoded.command);
    check(encoded.error.isEmpty() && encoded.topic == QStringLiteral("MapClickCmd") && encoded.payload == bytes,
          "content check changed " + hex.toStdString());
}

void samples()
{
    constexpr auto red = Team::Red, blue = Team::Blue;
    wire(red, "08001207010700000000001804284330013d0000e0414500007041", {}, {});
    wire(blue, "08001207656b0000000000180220033002", {}, {});
    wire(red, "1801206b30023d0000f04145000080bf", {}, {}); // Unused off-field coordinates.
    wire(blue, "18032067280030013d000000804500000000", {}, {}); // Own ID, unused ASCII, signed zero.
    wire(red, "", Style::MissingKind, Target::MissingType);
    wire(red, "18003000", Style::UnknownKind, Target::UnknownType);
    wire(red, "188402308102", Style::UnknownKind, Target::UnknownType);
    wire(blue, "180420033002", Style::MissingIcon, {});
    wire(blue, "1804200328c3023002", Style::InvalidIcon, {}); // 0x143 is not 'C'.
    wire(red, "1804206b28003001", Style::InvalidIcon, Target::MissingCoordinate);
    wire(blue, "1801200330013d00000000", {}, Target::MissingCoordinate);
    wire(blue, "1801200330014500000000", {}, Target::MissingCoordinate);
    wire(red, "180230023d000000004500000000", {}, Target::MissingOpponent);
    wire(red, "180220003002", {}, Target::UnknownOpponent);
    wire(red, "180220033002", {}, Target::OwnTeam);
    wire(blue, "180220023002", {}, Target::ReservedOpponent);
    wire(red, "180230013d0100e0414500007041", {}, Target::OutsideField);
    wire({}, "1802206b3002", {}, Target::MissingTeam);
    wire(static_cast<Team>(2), "180120013002", {}, Target::MissingTeam);
}

void icons()
{
    constexpr std::string_view letters = "CDEFGHIJKLNOQRSTUVWXYZ";
    MapClickCmd command;
    command.mode = 4;
    for (std::uint32_t code = 0; code < 256; ++code) {
        command.ascii = code;
        const bool allowed = letters.find(static_cast<char>(code)) != std::string_view::npos;
        const auto issue = mapClickStyleProblem(command);
        check(allowed ? !issue : issue == Style::InvalidIcon, "wrong ASCII decision for " + std::to_string(code));
    }
    command.ascii = 0xffffffffu;
    check(mapClickStyleProblem(command) == Style::InvalidIcon, "oversized icon");
    for (const auto kind : {1u, 2u, 3u}) {
        command.mode = kind;
        check(!mapClickStyleProblem(command), "non-custom kind used an icon");
    }
}

void field()
{
    // Rules §4.1 and P-004. Both teams report metres in the same closed rectangle.
    MapClickCmd command;
    command.type = 1;
    const auto inf = std::numeric_limits<float>::infinity();
    for (const auto x : {0.f, 28.f, std::nextafter(0.f, -inf), std::nextafter(28.f, inf)}) {
        for (const auto y : {0.f, 15.f, std::nextafter(0.f, -inf), std::nextafter(15.f, inf)}) {
            command.map_x = x;
            command.map_y = y;
            const bool corner = (x == 0 || x == 28) && (y == 0 || y == 15);
            for (const auto team : {Team::Red, Team::Blue}) {
                const auto issue = mapClickTargetProblem(command, team);
                check(corner ? !issue : issue == Target::OutsideField, "incorrect field boundary");
            }
        }
    }
    command.map_x = 12.5f;
    command.map_y = 3.25f;
    check(!mapClickTargetProblem(command, {}), "field metres should not depend on a team");
    command.enemy_id = 107;
    for (const auto value : {inf, -inf, std::numeric_limits<float>::quiet_NaN()}) {
        for (const bool x : {false, true}) {
            command.map_x = x ? value : 0.f;
            command.map_y = x ? 0.f : value;
            command.type = 1;
            check(mapClickTargetProblem(command, Team::Red) == Target::NonFiniteCoordinate, "non-finite point");
            command.type = 2;
            check(!mapClickTargetProblem(command, Team::Red), "opponent check used inactive coordinates");
            check(!encodeMapClickCmd(command).error.isEmpty(), "codec accepted non-finite inactive coordinates");
        }
    }
}

void opponents()
{
    // Appendix 2 gives team ownership, not a list of authorized targets.
    MapClickCmd command;
    command.type = 2;
    for (const auto id : {1u, 3u, 4u, 5u, 6u, 7u, 8u, 9u, 10u, 11u}) {
        command.enemy_id = id;
        check(!mapClickTargetProblem(command, Team::Blue), "red opponent");
        check(mapClickTargetProblem(command, Team::Red) == Target::OwnTeam, "red ally");
        command.enemy_id = id + 100;
        check(!mapClickTargetProblem(command, Team::Red), "blue opponent");
        check(mapClickTargetProblem(command, Team::Blue) == Target::OwnTeam, "blue ally");
    }
    command.enemy_id = 102;
    check(mapClickTargetProblem(command, Team::Red) == Target::ReservedOpponent, "reserved blue ID");
    for (const auto id : {12u, 100u, 112u, 0x0165u, 0xffffff65u, 0xffffffffu}) {
        command.enemy_id = id;
        check(mapClickTargetProblem(command, Team::Red) == Target::UnknownOpponent, "unknown or truncated ID");
    }
}
} // namespace

int main()
{
    try {
        samples();
        icons();
        field();
        opponents();
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
