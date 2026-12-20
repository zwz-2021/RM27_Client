#include "domain/MapClickRecipients.h"
#include "protocol/BasicCodec.h"

#include <cstdint>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <variant>
#include <vector>

namespace {
using namespace rm27::domain;
using namespace rm27::protocol;
using Issue = MapClickRecipientIssue;

void check(bool ok, const std::string &reason)
{
    if (!ok) throw std::runtime_error(reason);
}

// A bad recipient selection may still be a well-formed message. Keep its original bytes.
void wire(std::optional<Team> team, const QByteArray &hex, std::optional<Issue> expected)
{
    const auto bytes = QByteArray::fromHex(hex);
    const auto parsed = decodeMapClickCmd(bytes);
    check(parsed.command && parsed.error.isEmpty(), "structural decoder rejected " + hex.toStdString());
    check(mapClickRecipientProblem(*parsed.command, team) == expected, "wrong issue for " + hex.toStdString());
    const auto encoded = encodeMapClickCmd(*parsed.command);
    check(encoded.error.isEmpty() && encoded.topic == QStringLiteral("MapClickCmd") && encoded.payload == bytes,
          "recipient check changed " + hex.toStdString());
}

void selection(Team team, const std::vector<std::uint32_t> &ids, const QByteArray &hex)
{
    const auto built = makeMapClickRecipients(team, ids);
    const auto *bytes = std::get_if<std::string>(&built);
    check(bytes && *bytes == QByteArray::fromHex(hex).toStdString(), "wrong recipients for " + hex.toStdString());
    wire(team, "08001207" + hex, std::nullopt);
}

void reject(std::optional<Team> team, const std::vector<std::uint32_t> &ids, Issue expected)
{
    const auto built = makeMapClickRecipients(team, ids);
    const auto *issue = std::get_if<Issue>(&built);
    check(issue && *issue == expected, "expected selection issue " + std::to_string(static_cast<int>(expected)));
}

void selfTest()
{
    constexpr auto red = Team::Red, blue = Team::Blue;
    // RM27 §2.2.18, PDF 67–68. Recipients remain independent of the opponent in field 4.
    selection(red, {1, 7}, "01070000000000");
    selection(blue, {101, 107}, "656b0000000000");
    wire(red, "08001207010700000000001801206b3002", std::nullopt);
    wire(blue, "08001207656b0000000000180120013002", std::nullopt);
    selection(red, {3}, "03000000000000");
    selection(blue, {107, 103, 107}, "6b676b00000000");
    selection(red, {7, 5, 4, 3, 1, 6, 9}, "07050403010609");
    selection(blue, {109, 101, 108, 104, 103, 105, 107}, "6d656c6867696b");
    // Appendix 2 identifies sides even for field objects. This check grants no delivery rights.
    selection(red, {10, 11}, "0a0b0000000000");
    selection(blue, {110, 111}, "6e6f0000000000");

    reject(red, {}, Issue::EmptySelection);
    reject(blue, {101, 103, 104, 105, 106, 107, 108, 109}, Issue::TooMany);
    reject(red, {1, 0}, Issue::UnknownId);
    reject(red, {1, 2}, Issue::ReservedId);
    reject(blue, {102}, Issue::ReservedId);
    reject(red, {3, 103}, Issue::OtherTeam);
    reject(blue, {107, 1}, Issue::OtherTeam);
    // Narrowing first could turn a terminal ID or another large number into a valid robot.
    for (const auto id : {12u, 100u, 112u, 255u, 256u, 0x0101u, 0xffffff07u, 0xffffffffu})
        reject(red, {1, id}, Issue::UnknownId);
    reject(blue, {0x0165}, Issue::UnknownId);
    reject(std::nullopt, {1}, Issue::MissingTeam);
    reject(static_cast<Team>(2), {101}, Issue::MissingTeam);

    wire(red, "120701070000000000", Issue::MissingScope);
    wire(red, "088002120701070000000000", Issue::UnknownScope);
    wire(red, "0801", Issue::Broadcast);
    wire(blue, "0802120701070000000000", Issue::Broadcast);
    wire(std::nullopt, "0800120701070000000000", Issue::MissingTeam);
    wire(static_cast<Team>(2), "08001207656b0000000000", Issue::MissingTeam);
    wire(red, "0800", Issue::MissingList);
    wire(red, "0800120700000000000000", Issue::EmptySelection);
    wire(red, "0800120700010000000000", Issue::InvalidPadding);
    wire(blue, "080012076500000000006b", Issue::InvalidPadding);
    wire(red, "0800120701070304050602", Issue::ReservedId);
    wire(blue, "0800120766000000000000", Issue::ReservedId);
    wire(red, "0800120701070304050665", Issue::OtherTeam);
    wire(blue, "0800120701000000000000", Issue::OtherTeam);
    wire(red, "0800120701ff0000000000", Issue::UnknownId);
    for (const auto length : {0u, 1u, 6u, 8u}) {
        MapClickCmd cmd;
        cmd.is_send_all = 0;
        cmd.robot_id = std::string(length, '\1');
        check(mapClickRecipientProblem(cmd, red) == Issue::InvalidSize, "accepted wrong recipient byte count");
        check(!encodeMapClickCmd(cmd).error.isEmpty(), "encoded wrong recipient byte count");
    }
}
} // namespace

int main()
{
    try {
        selfTest();
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
