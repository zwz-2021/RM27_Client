#include "video/HevcFileDecoder.h"
#include <QCommandLineParser>
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QJsonDocument>
#include <QJsonObject>
#include <QThread>
#include <cstdio>
#include <optional>
#include <utility>

namespace {

using rm27::video::DecodedVideoFrame;
using rm27::video::HevcFileDecoder;

void writeEvent(const QJsonObject &event)
{
    const QByteArray line = QJsonDocument(event).toJson(QJsonDocument::Compact) + '\n';
    std::fwrite(line.constData(), 1, size_t(line.size()), stdout);
    std::fflush(stdout);
}

QJsonObject describeFrame(const DecodedVideoFrame &frame)
{
    const auto digest = QCryptographicHash::hash(frame.pixels, QCryptographicHash::Sha256);
    return {{"index", frame.index}, {"width", frame.width}, {"height", frame.height},
            {"sha256", QString::fromLatin1(digest.toHex())}};
}

QString resultStatus(const rm27::video::HevcDecodeResult &result)
{
    if (!result.error.isEmpty()) {
        return QStringLiteral("error");
    }
    if (result.stopped) {
        return QStringLiteral("stopped");
    }
    return result.diagnostic.isEmpty() ? QStringLiteral("completed") : QStringLiteral("completed_with_errors");
}

bool decodeFile(HevcFileDecoder &decoder, const QString &file, int stopAfterFrames,
                std::optional<DecodedVideoFrame> &previousFirst)
{
    std::optional<DecodedVideoFrame> first;
    // 首帧移交到调用线程，等解码结束后再读取像素。
    bool callbacksOffMainThread = true;
    const bool started = decoder.start(file, [&](DecodedVideoFrame frame) {
        callbacksOffMainThread = callbacksOffMainThread && !QThread::isMainThread();
        auto event = describeFrame(frame);
        event.insert("event", "frame");
        writeEvent(event);
        if (frame.index == stopAfterFrames) {
            decoder.requestStop();
        }
        if (!first) {
            first = std::move(frame);
        }
    });
    if (!started) {
        writeEvent({{"event", "summary"}, {"file", file}, {"status", "error"}, {"frames", 0},
                    {"error", QStringLiteral("无法开始后台解码")}, {"diagnostic", ""}});
        return false;
    }

    const auto result = decoder.waitForFinished();
    QJsonObject summary{{"event", "summary"}, {"file", file}, {"status", resultStatus(result)},
                        {"frames", result.frames}, {"error", result.error}, {"diagnostic", result.diagnostic}};
    if (first) {
        summary.insert("frameCallbacksOffMainThread", callbacksOffMainThread);
        summary.insert("firstFrameAfterClose", describeFrame(*first));
    }
    if (previousFirst) {
        summary.insert("previousFirstFrameAfterClose", describeFrame(*previousFirst));
    }
    writeEvent(summary);
    previousFirst = std::move(first);
    return result.error.isEmpty() && result.diagnostic.isEmpty();
}

} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    QCommandLineParser parser;
    parser.setApplicationDescription(QStringLiteral("逐帧核对本地 Annex B HEVC 短片的软件解码结果。"));
    parser.addHelpOption();
    const QCommandLineOption stopOption("stop-after", QStringLiteral("每个文件输出 N 帧后停止并回收解码器。"), "N");
    parser.addOption(stopOption);
    parser.addPositionalArgument("file", QStringLiteral("本地 Annex B HEVC 短片，可提供多个文件。"), "file...");
    parser.process(app);
    bool validLimit = false;
    const int stopAfterFrames = parser.value(stopOption).toInt(&validLimit);
    const auto files = parser.positionalArguments();
    if (files.isEmpty() || (parser.isSet(stopOption) && (!validLimit || stopAfterFrames < 1))) {
        parser.showHelp(2);
    }

    HevcFileDecoder decoder;
    std::optional<DecodedVideoFrame> previousFirst;
    bool passed = true;
    for (const auto &file : files) {
        if (!decodeFile(decoder, file, stopAfterFrames, previousFirst)) {
            passed = false;
        }
    }
    return passed ? 0 : 1;
}
