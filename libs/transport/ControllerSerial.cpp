#include "ControllerSerial.h"

#include <QLibrary>

#include <algorithm>
#include <memory>
#include <utility>

#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif

namespace rm27::transport {
namespace {

#ifdef Q_OS_WIN
constexpr DWORD readCapacityBytes = 4096;
constexpr unsigned long idlePollMs = 5;

QString ioError(const QString &step, DWORD code)
{
    return QStringLiteral("%1失败（Windows 错误 %2），请检查端口、占用和设备连接。").arg(step).arg(code);
}

QString configure(HANDLE port, const application::SerialSettings &settings)
{
    DCB config{};
    config.DCBlength = sizeof(config);
    if (!GetCommState(port, &config)) {
        return ioError(QStringLiteral("读取串口配置"), GetLastError());
    }

    // 原始二进制。禁止继承驱动上一次打开时的流控、丢零、错误字节替换与握手线输出。
    config.BaudRate = settings.baudRate;
    config.ByteSize = static_cast<BYTE>(settings.dataBits);
    config.StopBits = settings.stopBits == 1 ? ONESTOPBIT : TWOSTOPBITS;
    switch (settings.parity) {
    case application::SerialParity::None: config.Parity = NOPARITY; break;
    case application::SerialParity::Odd: config.Parity = ODDPARITY; break;
    case application::SerialParity::Even: config.Parity = EVENPARITY; break;
    default: return QStringLiteral("串口校验位不支持。");
    }
    config.fParity = config.Parity != NOPARITY;
    config.fBinary = TRUE;
    config.fOutxCtsFlow = config.fOutxDsrFlow = FALSE;
    config.fDtrControl = DTR_CONTROL_DISABLE;
    config.fRtsControl = RTS_CONTROL_DISABLE;
    config.fDsrSensitivity = FALSE;
    config.fOutX = config.fInX = FALSE;
    config.fNull = config.fErrorChar = config.fAbortOnError = FALSE;
    if (!SetCommState(port, &config)) {
        return ioError(QStringLiteral("设置串口参数"), GetLastError());
    }

    // MAXDWORD 配合读总超时为零，只取现有字节，空闲时不阻塞停用。
    COMMTIMEOUTS timeouts{};
    timeouts.ReadIntervalTimeout = MAXDWORD;
    if (!SetCommTimeouts(port, &timeouts) || !PurgeComm(port, PURGE_RXCLEAR)) {
        return ioError(QStringLiteral("初始化接收缓冲区"), GetLastError());
    }
    return {};
}
#endif

} // namespace

ControllerSerial::~ControllerSerial()
{
    stop();
    if (reader_) {
        reader_->wait();
        delete reader_;
    }
}

QStringList ControllerSerial::portNames() const
{
    QStringList names;
#ifdef Q_OS_WIN
    // 较旧系统没有 GetCommPorts，仍保留手填端口。枚举期间插拔时允许按新数量再取一次。
    using GetPorts = ULONG (WINAPI *)(PULONG, ULONG, PULONG);
    const auto getPorts = reinterpret_cast<GetPorts>(
        QLibrary::resolve(QStringLiteral("kernel32"), "GetCommPorts"));
    if (!getPorts) {
        return names;
    }
    ULONG count = 0;
    QList<ULONG> numbers(16);
    auto result = getPorts(numbers.data(), static_cast<ULONG>(numbers.size()), &count);
    if (result == ERROR_MORE_DATA) {
        numbers.resize(count);
        result = getPorts(numbers.data(), static_cast<ULONG>(numbers.size()), &count);
    }
    if (result == ERROR_SUCCESS) {
        numbers.resize(count);
        std::sort(numbers.begin(), numbers.end());
        for (auto number : numbers) {
            names.append(QStringLiteral("COM%1").arg(number));
        }
    }
#endif
    return names;
}

QString ControllerSerial::start(application::SerialSettings settings)
{
    if (reader_) {
        return QStringLiteral("串口尚未关闭。");
    }
    if (!settings.portNumber || !settings.baudRate
        || (settings.dataBits != 7 && settings.dataBits != 8)
        || (settings.stopBits != 1 && settings.stopBits != 2)) {
        return QStringLiteral("请检查端口、波特率、数据位和停止位。");
    }
    closing_ = false;
    const auto error = std::make_shared<QString>();
    reader_ = QThread::create([this, error, settings] {
        *error = readPort(settings);
        receiving_ = false;
    });
    connect(reader_, &QThread::finished, this, [this, error] {
        reader_->deleteLater();
        reader_ = nullptr;
        emit closed(closing_ ? QString{} : *error);
    }, Qt::QueuedConnection);
    reader_->start();
    return {};
}

void ControllerSerial::stop()
{
    if (reader_ && !closing_) {
        closing_ = true;
        receiving_ = false;
        reader_->requestInterruption();
    }
}

void ControllerSerial::discardBufferedInput()
{
    ++generation_;
}

bool ControllerSerial::deliver(QByteArray bytes, quint64 generation, Clock::time_point capturedAt)
{
    if (!freeSlots_.tryAcquire()) {
        return false;
    }
    // opened、数据和 finished 从同一线程顺序投递。停用后丢弃仍在排队的旧输入。
    QMetaObject::invokeMethod(this, [this, bytes = std::move(bytes), generation, capturedAt] {
        freeSlots_.release();
        if (closing_ || !receiving() || generation != generation_.load()) {
            return;
        }
        if (bytes.isEmpty()) {
            emit opened();
        } else {
            emit chunkReceived(bytes, capturedAt);
        }
    }, Qt::QueuedConnection);
    return true;
}

QString ControllerSerial::readPort(application::SerialSettings settings)
{
#ifdef Q_OS_WIN
    const auto path = QStringLiteral("\\\\.\\COM%1").arg(settings.portNumber);
    const auto handle = CreateFileW(reinterpret_cast<LPCWSTR>(path.utf16()), GENERIC_READ, 0, nullptr,
                                    OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (handle == INVALID_HANDLE_VALUE) {
        return ioError(QStringLiteral("打开串口"), GetLastError());
    }
    const std::unique_ptr<void, decltype(&CloseHandle)> port(handle, &CloseHandle);
    if (const auto error = configure(port.get(), settings); !error.isEmpty()) {
        return error;
    }
    auto generation = generation_.load();
    receiving_ = true;
    if (!deliver({}, generation, Clock::now())) {
        return QStringLiteral("串口接收队列未清空。");
    }
    while (!QThread::currentThread()->isInterruptionRequested()) {
        const auto requested = generation_.load();
        if (generation != requested) {
            if (!PurgeComm(port.get(), PURGE_RXCLEAR)) {
                return ioError(QStringLiteral("清理转发前串口数据"), GetLastError());
            }
            generation = requested;
        }
        DWORD errors = 0;
        COMSTAT state{};
        if (!ClearCommError(port.get(), &errors, &state)) {
            return ioError(QStringLiteral("查询串口"), GetLastError());
        }
        if (errors != 0) {
            return QStringLiteral("串口接收异常（通信错误 %1），数据可能不完整，已停止读取。").arg(errors);
        }
        if (!state.cbInQue) {
            QThread::msleep(idlePollMs);
            continue;
        }

        QByteArray buffer(readCapacityBytes, Qt::Uninitialized);
        DWORD receivedBytes = 0;
        const auto capturedAt = Clock::now();
        if (!ReadFile(port.get(), buffer.data(), readCapacityBytes, &receivedBytes, nullptr)) {
            return ioError(QStringLiteral("读取串口"), GetLastError());
        }
        if (receivedBytes > 0) {
            buffer.resize(receivedBytes);
            if (!deliver(std::move(buffer), generation, capturedAt)) {
                return QStringLiteral("串口接收队列已满，已停止读取，请检查界面响应。");
            }
        } else {
            QThread::msleep(idlePollMs);
        }
    }
    return {};
#else
    Q_UNUSED(settings)
    return QStringLiteral("重装串口采集需要 Windows。");
#endif
}

} // namespace rm27::transport
