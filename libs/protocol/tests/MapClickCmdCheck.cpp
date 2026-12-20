#include "protocol/BasicCodec.h"

#include <QCoreApplication>
#include <QStringList>
#include <QTextStream>
#include <limits>
#include <stdexcept>
#include <string>
#include <type_traits>

namespace {
using namespace rm27::protocol;
using rm27::domain::MapClickCmd;

void check(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

QByteArray normalize(const QByteArray &wire)
{
    const auto parsed = decodeMapClickCmd(wire);
    if (!parsed.command || !parsed.error.isEmpty()) return "invalid";
    const auto result = encodeMapClickCmd(*parsed.command);
    check(result.error.isEmpty() && result.topic == QStringLiteral("MapClickCmd"), "cannot re-encode request");
    return result.payload.isEmpty() ? QByteArray("-") : result.payload.toHex();
}

void expect(const QByteArray &wire, const MapClickCmd &value)
{
    const auto encoded = encodeMapClickCmd(value);
    check(encoded.topic == QStringLiteral("MapClickCmd") && encoded.error.isEmpty() && encoded.payload == wire,
          "incorrect request bytes or topic");
    const auto parsed = decodeMapClickCmd(wire);
    check(parsed.error.isEmpty() && parsed.command, "valid request rejected");
    const auto &actual = *parsed.command;
    check(actual.is_send_all == value.is_send_all && actual.robot_id == value.robot_id
          && actual.mode == value.mode && actual.enemy_id == value.enemy_id && actual.ascii == value.ascii
          && actual.type == value.type && actual.map_x == value.map_x && actual.map_y == value.map_y,
          "request lost field presence, value or recipient order");
    check(normalize(wire) == (wire.isEmpty() ? QByteArray("-") : wire.toHex()), "changed signed zero or wire order");
}

void reject(const QByteArray &wire)
{
    const auto parsed = decodeMapClickCmd(wire);
    check(!parsed.command && !parsed.error.isEmpty(), "invalid wire yielded a partial request");
}

void rejectValue(const MapClickCmd &value)
{
    const auto result = encodeMapClickCmd(value);
    check(!result.error.isEmpty() && result.payload.isEmpty() && result.topic.isEmpty(), "invalid request encoded");
}

void selfTest()
{
    // RM27 table 2-1 and §2.2.18. The same field layout does not imply the same direction.
    static_assert(!std::is_constructible_v<rm27::domain::BasicMessage, MapClickCmd>);
    static_assert(MapClickCmd::recipientBytes == 7);
    const auto &contract = mapClickCmdContract;
    check(QString::fromLatin1(contract.name) == QStringLiteral("MapClickCmd") && contract.frequencyHz == 0
          && contract.maximumQos == 1, "expected triggered MapClickCmd, maximum QoS 1");
    const auto red = QByteArray::fromHex("0800 1207 01070000000000 1804 285a 3001 3d00006040 4500001241");
    const auto blue = QByteArray::fromHex("0800 1207 656b0000000000 1802 2003 3002");
    expect(red, {0, std::string{1, 7, 0, 0, 0, 0, 0}, 4, {}, 90, 1, 3.5f, 9.125f});
    expect(blue, {0, std::string{101, 107, 0, 0, 0, 0, 0}, 2, 3, {}, 2, {}, {}});
    for (const auto name : {"MapClickCmd", "MapClickInfoNotify", "mapclickcmd"}) {
        const auto topic = QString::fromLatin1(name);
        const auto received = decode(topic, red);
        check(!contractFor(topic) && !received.message && !received.error.isEmpty(), "unexpected downlink");
    }

    // Exercise every presence mask, including an empty body and a seven-byte zero list.
    QByteArray all;
    for (int bits = 0; bits < 256; ++bits) {
        QByteArray hex;
        MapClickCmd mark;
        if (bits & 1) { mark.is_send_all = 0; hex += "0800"; }
        if (bits & 2) { mark.robot_id = std::string(7, '\0'); hex += "120700000000000000"; }
        if (bits & 4) { mark.mode = 0; hex += "1800"; }
        if (bits & 8) { mark.enemy_id = 0; hex += "2000"; }
        if (bits & 16) { mark.ascii = 0; hex += "2800"; }
        if (bits & 32) { mark.type = 0; hex += "3000"; }
        if (bits & 64) { mark.map_x = -0.f; hex += "3d00000080"; }
        if (bits & 128) { mark.map_y = 0.f; hex += "4500000000"; }
        all = QByteArray::fromHex(hex);
        expect(all, mark);
    }

    // These are raw codec probes. They do not establish permission to send any combination.
    constexpr auto max = std::numeric_limits<std::uint32_t>::max();
    expect(QByteArray::fromHex("0801 1207 00ff0100800007 18ffffffff0f 208001 284d 3002 3dffff7f7f 45ffff7fff"),
           {1, QByteArray::fromHex("00ff0100800007").toStdString(), max, 128, 77, 2,
            std::numeric_limits<float>::max(), std::numeric_limits<float>::lowest()});
    expect(QByteArray::fromHex("0802 1801 2065 3002"), {2, {}, 1, 101, {}, 2, {}, {}});
    const auto extensions = QByteArray::fromHex("4801 4a021200 4b12004c 510000000000000000 5d00000000");
    check(normalize(red + extensions + blue + all) == all.toHex(), "last valid occurrence must win");
    check(normalize(extensions + red) == red.toHex(), "opaque extensions changed the request");

    // Check malformed values on both sides of a valid copy of every field.
    for (const auto *hex : {"0a00", "1000", "1a00", "2200", "2a00", "3200", "3800", "4000",
                            "088080808010", "188080808010", "208080808010", "288080808010", "308080808010",
                            "3d0000807f", "3d000080ff", "3d0000c07f", "450000807f", "45000080ff", "450000c07f"}) {
        const auto bad = QByteArray::fromHex(hex);
        reject(bad + all);
        reject(all + bad);
    }
    for (int size : {0, 1, 6, 8, 14}) {
        const auto bad = QByteArray::fromHex("12") + char(size) + QByteArray(size, '\0');
        reject(bad + red);
        reject(blue + bad);
        MapClickCmd request;
        request.robot_id = std::string(size, '\0');
        rejectValue(request);
    }
    for (auto field : {&MapClickCmd::map_x, &MapClickCmd::map_y}) {
        constexpr auto inf = std::numeric_limits<float>::infinity();
        for (auto value : {inf, -inf, std::numeric_limits<float>::quiet_NaN()}) {
            MapClickCmd request;
            request.*field = value;
            rejectValue(request);
        }
    }
    for (const auto *hex : {"00", "80", "1207010700", "3080", "3d000000", "450000", "4880808080808080808002",
                            "4a8080808010", "4b", "4b120054", "4c", "4e", "550000"}) {
        reject(red + QByteArray::fromHex(hex));
    }
    const QByteArray padding(1024 * 1024 - 4, '\0');
    check(normalize(QByteArray::fromHex("4afcff3f") + padding) == "-", "local payload limit");
    reject(QByteArray::fromHex("4afdff3f") + padding + '\0');
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    const auto args = app.arguments();
    try {
        if (args.size() == 1) {
            selfTest();
            return 0;
        }
        check(args.size() >= 3 && args[1] == QStringLiteral("--normalize"), "expected --normalize HEX... (- for empty)");
        QTextStream out(stdout);
        for (qsizetype i = 2; i < args.size(); ++i) {
            const auto text = args[i].toLatin1();
            const auto wire = QByteArray::fromHex(text);
            if (text != "-" && (text.isEmpty() || text.toLower() != wire.toHex())) out << "invalid\n";
            else out << normalize(wire) << '\n';
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
