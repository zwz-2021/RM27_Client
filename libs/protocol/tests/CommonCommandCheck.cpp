#include "protocol/CommonCommandCodec.h"

#include <QCoreApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTextStream>
#include <array>
#include <limits>
#include <stdexcept>
#include <utility>

using namespace rm27::protocol;

namespace {

void check(bool condition, const char *description)
{
    if (!condition) {
        throw std::runtime_error(description);
    }
}

void expectBytes(const EncodeResult &result, const char *hex)
{
    check(result.error.isEmpty(), "valid command must encode");
    check(result.topic == QStringLiteral("CommonCommand"), "send topic");
    check(result.payload == QByteArray::fromHex(hex), "independent fixed wire bytes");
}

void checkFixedPayloads()
{
    // P-006 按 RM26 调用值独立写出字节，不用待验编码器生成期望值。
    struct Sample {
        std::int64_t cmd;
        std::int64_t param;
        const char *hex;
    };
    const std::array<Sample, 7> samples{{
        {1, 100, "08011064"}, {2, 10, "0802100a"},
        {3, 0, "0803"}, {4, 0, "0804"},
        {5, 100, "08051064"}, {5, 10, "0805100a"},
        {6, 60, "0806103c"},
    }};
    for (const auto &sample : samples) {
        expectBytes(encodeCommonCommand(sample.cmd, sample.param), sample.hex);
        const auto decoded = decodeCommonCommand(QByteArray::fromHex(sample.hex));
        check(decoded.message.has_value() && decoded.error.isEmpty(), "fixed payload decode");
        check(decoded.message->cmd_type == sample.cmd, "command number retained");
        check(decoded.message->param.value_or(0) == sample.param, "parameter value retained");
        check(decoded.message->param.has_value() == (sample.param != 0), "RM26 zero omission");
    }

    // 普通兑换按本赛季步长。这里只验线上数值，不验全队剩余额度。
    expectBytes(encodeExchange17mm(10), "0801100a");
    expectBytes(encodeExchange42mm(1), "08021001");
    expectBytes(encodeExchange17mm(1000), "080110e807");
    expectBytes(encodeExchange42mm(300), "080210ac02");
    expectBytes(encodeExchange42mm(4294967295LL), "080210ffffffff0f");
    expectBytes(encodeConfirmRespawn(), "0803");
    expectBytes(encodeImmediateRespawn(), "0804");
    expectBytes(encodeRemoteAmmo17mm(), "08051064");
    expectBytes(encodeRemoteAmmo42mm(), "0805100a");
    expectBytes(encodeRemoteHeal(), "0806103c");
    expectBytes(encodeRemoteHeal(1), "08061001");
    expectBytes(encodeRemoteHeal(100), "08061064");
}

void checkInvalidParameters()
{
    const std::pair<std::int64_t, std::int64_t> invalid[] = {
        {0, 0}, {7, 10}, {-1, 10}, {4294967297LL, 10},
        {1, -10}, {2, -1}, {1, 4294967300LL}, {2, 4294967296LL},
        {1, 0}, {1, 1}, {1, 11}, {2, 0},
        {3, 1}, {3, 101}, {4, 1}, {4, 101},
        {5, 0}, {5, 20}, {5, 1000}, {6, 0}, {6, 101},
    };
    for (const auto &[cmd, param] : invalid) {
        const auto result = encodeCommonCommand(cmd, param);
        check(!result.error.isEmpty() && result.payload.isEmpty() && result.topic.isEmpty(),
              "invalid request must not produce a publishable command");
    }
    check(!encodeExchange17mm(11).error.isEmpty(), "17mm wrapper validation");
    check(!encodeExchange42mm(0).error.isEmpty(), "42mm wrapper validation");
    check(!encodeRemoteHeal(101).error.isEmpty(), "heal wrapper validation");
}

void checkFieldPresence()
{
    // 复活请求中，省略零与显式零均有效，解码后仍可区分。
    for (const int cmd : {3, 4}) {
        QByteArray missing;
        missing.append(char(0x08)).append(static_cast<char>(cmd));
        const auto absent = decodeCommonCommand(missing);
        check(absent.message.has_value() && !absent.message->param.has_value(),
              "respawn omitted param stays absent");
        const auto explicitZero = decodeCommonCommand(missing + QByteArray::fromHex("1000"));
        check(explicitZero.message.has_value() && explicitZero.message->param.has_value()
                  && *explicitZero.message->param == 0,
              "respawn explicit zero stays present");
    }
    const char *invalidPayloads[] = {
        "", "100a", "0800", "0807", "0801", "0802", "0805", "0806",
        "080110", "08011080", "080210ac", "08", "0801100b", "08021000",
        "08031001", "08041065", "08051014", "08061065", "08061000",
    };
    for (const auto *hex : invalidPayloads) {
        const auto decoded = decodeCommonCommand(QByteArray::fromHex(hex));
        check(!decoded.message.has_value() && !decoded.error.isEmpty(),
              "missing, malformed or invalid fields rejected");
    }
    const auto withUnknown = decodeCommonCommand(QByteArray::fromHex("080210ac02f80107"));
    check(withUnknown.message.has_value() && withUnknown.message->cmd_type == 2
              && withUnknown.message->param == 300,
          "unknown Protobuf fields do not alter known fields");
}

void checkSendOnlyContract()
{
    check(QString::fromLatin1(commonCommandContract.name) == QStringLiteral("CommonCommand"),
          "contract topic metadata");
    check(commonCommandContract.frequencyHz == 10 && commonCommandContract.maximumQos == 1
              && commonCommandMinimumIntervalMs == 100,
          "10Hz/QoS1/100ms contract metadata (not a runtime timing test)");
    check(contractFor(QStringLiteral("CommonCommand")) == nullptr,
          "send-only command must not become a receive subscription");
    const auto receive = decode(QStringLiteral("CommonCommand"), QByteArray::fromHex("08031000"));
    check(!receive.message.has_value() && !receive.error.isEmpty(),
          "basic receive codec must reject send-only CommonCommand");
}

QByteArray parseHex(const QString &text)
{
    const QByteArray hex = text.toLatin1();
    check(hex.size() % 2 == 0, "hex requires complete bytes");
    for (char c : hex) {
        check((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'),
              "invalid hex character");
    }
    return QByteArray::fromHex(hex);
}

} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        const auto args = app.arguments();
        if (args.size() == 4 && args[1] == QStringLiteral("--encode")) {
            bool cmdOk = false;
            bool paramOk = false;
            const auto cmd = args[2].toLongLong(&cmdOk);
            const auto param = args[3].toLongLong(&paramOk);
            check(cmdOk && paramOk, "encode arguments must be signed 64-bit integers");
            const auto result = encodeCommonCommand(cmd, param);
            if (!result.error.isEmpty()) {
                QTextStream(stderr) << result.error << '\n';
                return 1;
            }
            QTextStream(stdout) << result.payload.toHex() << '\n';
            return 0;
        }
        if (args.size() == 3 && args[1] == QStringLiteral("--decode")) {
            const auto result = decodeCommonCommand(parseHex(args[2]));
            if (!result.message) {
                QTextStream(stderr) << result.error << '\n';
                return 1;
            }
            const auto &message = *result.message;
            QJsonObject value;
            value.insert(QStringLiteral("cmd_type"), static_cast<double>(message.cmd_type));
            value.insert(QStringLiteral("has_param"), message.param.has_value());
            value.insert(QStringLiteral("param"), message.param
                ? QJsonValue(static_cast<double>(*message.param)) : QJsonValue(QJsonValue::Null));
            QTextStream(stdout) << QJsonDocument(value).toJson(QJsonDocument::Compact) << '\n';
            return 0;
        }
        check(args.size() == 1, "usage: RM27_CommonCommandCheck [--encode cmd param | --decode hex]");
        checkFixedPayloads();
        checkInvalidParameters();
        checkFieldPresence();
        checkSendOnlyContract();
        QTextStream(stdout) << "CommonCommand parameter/wire checks passed; no network or device validation.\n";
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
