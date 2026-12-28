#include "video/HevcDecodeProcess.h"

#include <QCoreApplication>
#include <QDeadlineTimer>
#include <QDir>
#include <QFileInfo>
#include <QLocalServer>
#include <QLocalSocket>
#include <QProcess>
#include <QStandardPaths>
#include <QUuid>
#include <array>
#include <exception>
#include <utility>

namespace rm27::video {
namespace {

constexpr int MaxWidth = 1920;
constexpr int MaxHeight = 1080;
// 允许编码端将 1080 行补齐到 1088 行，送给界面的画面仍限 1080 行。
constexpr int MaxCodedPixels = MaxWidth * 1088;
constexpr int ShortClipTimeoutMs = 120000;
constexpr int StopPollMs = 50;
constexpr int StreamPollMs = 5;
constexpr int MaxHeaderBytes = 1024;
constexpr int MaxDiagnosticBytes = 4096;
constexpr int PixelPipeBufferBytes = 256 * 1024;

// 每段 YUV4MPEG2 流先给出尺寸，随后每个 FRAME 标记对应一帧固定长度的像素。
class PixelPipe {
public:
    PixelPipe(QLocalSocket &socket, const std::atomic_bool &stopRequested,
              QDeadlineTimer deadline, QString &error, int pollMs, const std::function<void()> &pump)
        : socket_(socket), stopRequested_(stopRequested), deadline_(deadline), error_(error),
          pollMs_(pollMs), pump_(pump)
    {
    }

    QByteArray readLine()
    {
        QByteArray line;
        while (waitForData()) {
            char byte;
            if (!socket_.getChar(&byte)) {
                error_ = socket_.errorString();
                return {};
            }
            if (byte == '\n') {
                if (line.isEmpty()) {
                    error_ = QStringLiteral("FFmpeg 像素流的头部为空");
                }
                return line;
            }
            line.append(byte);
            if (line.size() >= MaxHeaderBytes) {
                error_ = QStringLiteral("FFmpeg 像素流的头部过长");
                return {};
            }
        }
        if (!line.isEmpty() && error_.isEmpty() && !stopRequested_) {
            error_ = QStringLiteral("FFmpeg 像素流的头部中断");
        }
        return {};
    }

    QByteArray readPixels(int frameBytes)
    {
        // 已交付的画面可能仍由控件持有。四个槽位均被占用时单独分配，不覆盖旧帧。
        QByteArray temporary;
        QByteArray *pixels = &temporary;
        for (auto &slot : pixelBuffers_) {
            if (slot.isEmpty() || slot.isDetached()) {
                pixels = &slot;
                break;
            }
        }
        if (pixels->size() != frameBytes) {
            *pixels = QByteArray(frameBytes, Qt::Uninitialized);
        }
        char *output = pixels->data();
        qsizetype receivedBytes = 0;
        while (receivedBytes < frameBytes && waitForData()) {
            const auto count = socket_.read(output + receivedBytes, frameBytes - receivedBytes);
            if (count <= 0) {
                error_ = socket_.errorString();
                return {};
            }
            receivedBytes += count;
        }
        if (receivedBytes == frameBytes) {
            return *pixels;
        }
        if (error_.isEmpty() && !stopRequested_) {
            error_ = QStringLiteral("FFmpeg 像素流在帧内中断");
        }
        return {};
    }

private:
    bool waitForData()
    {
        while (!stopRequested_) {
            if (deadline_.hasExpired()) {
                error_ = QStringLiteral("本地短片解码超时");
                return false;
            }
            if (socket_.bytesAvailable() > 0) {
                return true;
            }
            if (socket_.state() == QLocalSocket::UnconnectedState) {
                break;
            }
            if (pump_) {
                pump_();
            }
            if (!socket_.waitForReadyRead(pollMs_)) {
                QCoreApplication::processEvents(); // 未出画时也要读取错误输出。
            }
        }
        return false;
    }

    // 各段独立复用。在 1080p 下最多按需保留 4 份 3110400 字节的像素。
    std::array<QByteArray, 4> pixelBuffers_;
    QLocalSocket &socket_;
    const std::atomic_bool &stopRequested_;
    QDeadlineTimer deadline_;
    QString &error_;
    int pollMs_;
    const std::function<void()> &pump_;
};

bool parseFormat(const QByteArray &header, int &width, int &height)
{
    const auto fields = header.split(' ');
    if (fields.first() != "YUV4MPEG2") {
        return false;
    }
    bool yuv420p = false;
    for (const auto &field : fields) {
        if (field.startsWith('W')) {
            width = field.sliced(1).toInt();
        } else if (field.startsWith('H')) {
            height = field.sliced(1).toInt();
        } else if (field.startsWith('C')) {
            yuv420p = field == "C420" || field == "C420jpeg" ||
                      field == "C420mpeg2" || field == "C420paldv";
        }
    }
    return yuv420p && width > 0 && width <= MaxWidth && height > 0 && height <= MaxHeight;
}

void deliverFrames(QLocalSocket &socket, const std::atomic_bool &stopRequested, QDeadlineTimer deadline,
                   const HevcFileDecoder::FrameHandler &onFrame, HevcDecodeResult &result,
                   int pollMs, const std::function<void()> &pump)
{
    PixelPipe pipe(socket, stopRequested, deadline, result.error, pollMs, pump);
    const auto header = pipe.readLine();
    if (header.isEmpty()) {
        return;
    }
    int width = 0;
    int height = 0;
    if (!parseFormat(header, width, height)) {
        result.error = QStringLiteral("不支持的 FFmpeg 像素流格式：%1").arg(QString::fromLatin1(header));
        return;
    }
    const int chromaPlaneBytes = ((width + 1) / 2) * ((height + 1) / 2);
    const int frameBytes = width * height + 2 * chromaPlaneBytes;
    while (!stopRequested) {
        const auto marker = pipe.readLine();
        if (marker.isEmpty()) {
            break; // 文件末尾、主动停止或管道已经报告错误。
        }
        if (marker != "FRAME" && !marker.startsWith("FRAME ")) {
            result.error = QStringLiteral("FFmpeg 像素流缺少帧标记");
            break;
        }
        auto pixels = pipe.readPixels(frameBytes);
        if (pixels.isEmpty() || stopRequested) {
            break;
        }
        onFrame({++result.frames, width, height, std::move(pixels)});
        QCoreApplication::processEvents(); // 持续出画时也需及时处理诊断。
        if (pump) {
            pump();
        }
    }
}

QString decoderExecutable()
{
#ifdef Q_OS_WIN
    // 独立包只用随包的解码器。换工作目录或 PATH 不能改变已交付版本。
    const QDir root(QCoreApplication::applicationDirPath());
    const auto bundled = root.absoluteFilePath(QStringLiteral("runtime/ffmpeg/ffmpeg.exe"));
    if (QFileInfo(bundled).isFile() || root.exists(QStringLiteral("release-manifest.json"))
        || root.exists(QStringLiteral("runtime/ffmpeg"))) {
        return bundled;
    }
#endif
    // 源码构建没有发行目录，沿用开发工具链。避免让子进程从当前工作目录查找程序。
    QStringList directories;
    const auto paths = qEnvironmentVariable("PATH").split(QDir::listSeparator(), Qt::SkipEmptyParts);
    for (const auto &path : paths) {
        if (QDir::isAbsolutePath(path)) {
            directories.append(path);
        }
    }
    return directories.isEmpty() ? QString{} : QStandardPaths::findExecutable(QStringLiteral("ffmpeg"), directories);
}

QStringList decoderArguments(const QFileInfo &input, const QString &destination, bool streaming)
{
    QStringList arguments{"-hide_banner", "-nostdin", "-y", "-loglevel", "error",
        "-protocol_whitelist", streaming ? "pipe" : "file", "-hwaccel", "none", "-c:v", "hevc",
        "-threads", "2", "-max_pixels", QString::number(MaxCodedPixels), "-err_detect", "explode"};
    if (streaming) {
        // 中途加入时可能连续缺参数集，恢复后不能仅因早期错误比例高而报告整段失败。
        // 格式转换线程与 HEVC 解码线程分别限制。
        arguments << "-probesize" << "32" << "-analyzeduration" << "1" << "-max_error_rate" << "1"
                  << "-filter_threads" << "1";
    }
    arguments << QStringList{"-f", "hevc", "-i", streaming ? QStringLiteral("pipe:0") : input.absoluteFilePath(),
        "-map", "0:v:0",
        "-fps_mode", "passthrough", "-pix_fmt", "yuv420p", "-f", "yuv4mpegpipe",
        "-flush_packets", "1", destination};
    return arguments;
}

void readDecoderOutput(QLocalServer &server, QProcess &decoder,
                       const std::atomic_bool &stopRequested, QDeadlineTimer deadline,
                       const HevcFileDecoder::FrameHandler &onFrame, HevcDecodeResult &result,
                       int pollMs, const std::function<void()> &pump)
{
    while (!stopRequested && !deadline.hasExpired() && !server.hasPendingConnections()) {
        if (pump) {
            QCoreApplication::processEvents();
            pump();
        }
        server.waitForNewConnection(pollMs);
        if (decoder.state() == QProcess::NotRunning || decoder.waitForFinished(0)) {
            break;
        }
    }
    if (auto *socket = server.nextPendingConnection()) {
        socket->setReadBufferSize(PixelPipeBufferBytes);
        try {
            deliverFrames(*socket, stopRequested, deadline, onFrame, result, pollMs, pump);
        } catch (const std::exception &e) {
            result.error = QStringLiteral("像素帧交付失败：%1").arg(QString::fromUtf8(e.what()));
        } catch (...) {
            result.error = QStringLiteral("像素帧交付失败");
        }
    }
}

} // namespace

HevcDecodeResult detail::decodeHevc(const QString &file, const std::atomic_bool &stopRequested,
                                    const HevcFileDecoder::FrameHandler &onFrame,
                                    const std::function<void(QProcess &)> &pumpInput,
                                    const std::function<void(const QString &)> &onDiagnostic)
{
    HevcDecodeResult result;
    const QFileInfo input(file);
    if (!pumpInput && !input.isFile()) {
        result.error = QStringLiteral("找不到本地视频文件：%1").arg(file);
        return result;
    }
    if (stopRequested) {
        result.stopped = true;
        return result;
    }

    const auto executable = decoderExecutable();
    if (executable.isEmpty()) {
        result.error = QStringLiteral("未找到 FFmpeg，请检查开发环境 PATH 或重新解压完整发行包。");
        return result;
    }
    if (!QFileInfo(executable).isFile()) {
        result.error = QStringLiteral("发行包缺少 runtime/ffmpeg/ffmpeg.exe，请重新解压完整发行包。");
        return result;
    }

    // Windows 标准输出可能提前读完整个文件，改用有限读缓冲的本机像素管道。
    QLocalServer server;
    server.setSocketOptions(QLocalServer::UserAccessOption);
    if (!server.listen("rm27-hevc-" + QUuid::createUuid().toString(QUuid::WithoutBraces))) {
        result.error = QStringLiteral("无法打开本机像素管道：%1").arg(server.errorString());
        return result;
    }
#ifdef Q_OS_WIN
    const auto destination = server.fullServerName(); // Windows 通过命名管道接收 FFmpeg 输出。
#else
    const auto destination = "unix:" + server.fullServerName();
#endif

    QByteArray diagnostics;
    QProcess decoder;
    const auto drainDiagnostics = [&] {
        const auto bytes = decoder.readAllStandardError();
        if (!bytes.isEmpty()) {
            diagnostics = (diagnostics + bytes.right(MaxDiagnosticBytes)).right(MaxDiagnosticBytes);
            if (onDiagnostic) {
                onDiagnostic(QString::fromUtf8(diagnostics.trimmed()));
            }
        }
    };
    QObject::connect(&decoder, &QProcess::readyReadStandardError, drainDiagnostics);
    decoder.setStandardOutputFile(QProcess::nullDevice());
    const auto arguments = decoderArguments(input, destination, bool(pumpInput));
    decoder.start(executable, arguments, pumpInput ? QIODevice::ReadWrite : QIODevice::ReadOnly);
    const QDeadlineTimer deadline = pumpInput ? QDeadlineTimer(QDeadlineTimer::Forever)
                                               : QDeadlineTimer(ShortClipTimeoutMs);
    const int pollMs = pumpInput ? StreamPollMs : StopPollMs;
    std::function<void()> pump;
    if (pumpInput) {
        pump = [&] { pumpInput(decoder); };
    }
    if (!decoder.waitForStarted()) {
        result.error = QStringLiteral("无法启动 FFmpeg，请检查解码器及其运行依赖：%1").arg(decoder.errorString());
    } else {
        readDecoderOutput(server, decoder, stopRequested, deadline, onFrame, result, pollMs, pump);
        while (!stopRequested && result.error.isEmpty() && !deadline.hasExpired()
               && decoder.state() != QProcess::NotRunning) {
            if (pump) {
                pump();
            }
            decoder.waitForFinished(pollMs);
        }
        if (!stopRequested && deadline.hasExpired() && result.error.isEmpty()) {
            result.error = QStringLiteral("本地短片解码超时");
        }
    }
    result.stopped = stopRequested.load();
    if (decoder.state() != QProcess::NotRunning) {
        decoder.kill();
        decoder.waitForFinished(-1);
    }
    drainDiagnostics();
    result.diagnostic = QString::fromUtf8(diagnostics.trimmed());
    if (result.error.isEmpty() && !result.stopped) {
        if (decoder.exitStatus() != QProcess::NormalExit || decoder.exitCode() != 0) {
            result.error = QStringLiteral("FFmpeg 解码失败（退出码 %1）").arg(decoder.exitCode());
        } else if (!result.frames) {
            result.error = QStringLiteral("未解码出完整视频帧");
        }
    }
    return result;
}

} // namespace rm27::video
