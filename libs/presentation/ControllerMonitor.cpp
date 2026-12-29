#include "ControllerMonitor.h"

#include "application/ClientSession.h"
#include "domain/CustomControl.h"

#include <QRegularExpression>

namespace rm27::presentation {
namespace {

using Clock = application::ControllerPort::Clock;
using Milliseconds = std::chrono::milliseconds;

std::optional<quint8> markerByte(const QString &text)
{
    static const QRegularExpression pattern(QStringLiteral("^(?:0[xX])?([0-9a-fA-F]{2})$"));
    const auto match = pattern.match(text.trimmed());
    if (!match.hasMatch()) {
        return {};
    }
    return static_cast<quint8>(match.captured(1).toUInt(nullptr, 16));
}

QString hexByte(quint8 value)
{
    return QStringLiteral("%1").arg(value, 2, 16, QLatin1Char('0')).toUpper();
}

std::optional<application::SerialSettings> serialSettings(
    const QString &portName, const QString &baud, int dataBits, const QString &parity, int stopBits)
{
    static const QRegularExpression portPattern(QStringLiteral("^COM[1-9][0-9]*$"));
    static const QRegularExpression baudPattern(QStringLiteral("^[1-9][0-9]*$"));
    const auto number = portName.mid(3).toUInt();
    const auto baudRate = baud.trimmed().toUInt();
    if (!portPattern.match(portName).hasMatch() || !number
        || !baudPattern.match(baud.trimmed()).hasMatch() || !baudRate) {
        return {};
    }
    using Parity = application::SerialParity;
    Parity check = Parity::None;
    if (parity == QStringLiteral("O")) {
        check = Parity::Odd;
    } else if (parity == QStringLiteral("E")) {
        check = Parity::Even;
    } else if (parity != QStringLiteral("N")) {
        return {};
    }
    return application::SerialSettings{number, baudRate, dataBits, check, stopBits};
}

} // namespace

ControllerMonitor::ControllerMonitor(application::ControllerPort &port, application::ClientSession &session)
    : port_(port), session_(session), relay_(port, session)
{
    // 仅节流显示。拆帧和超时均使用读取时间，转发不等界面刷新。
    constexpr int displayIntervalMs = 125;
    update_.setInterval(displayIntervalMs);
    connect(&update_, &QTimer::timeout, this, [this] {
        relay_.refresh();
        emit changed();
    });
    connect(&port_, &application::ControllerPort::opened, this, [this] {
        if (!closing_) {
            online_ = true;
            update_.start();
            emit changed();
        }
    });
    connect(&port_, &application::ControllerPort::chunkReceived, this,
            [this](const QByteArray &bytes, Clock::time_point capturedAt) {
        if (!online_) {
            return;
        }
        totalBytes_ += bytes.size();
        lastRead_ = capturedAt;
        constexpr int previewBytes = 20;
        rawPreview_ = (rawPreview_ + bytes.right(previewBytes)).right(previewBytes);
        if (binaryPort_) {
            relay_.receive(bytes, capturedAt);
        }
    });
    connect(&port_, &application::ControllerPort::closed, this, &ControllerMonitor::finish);
}

QString ControllerMonitor::status() const
{
    if (!online_) {
        return detail_.isEmpty() ? QStringLiteral("串口未打开") : detail_;
    }
    const auto recent = lastRead_
        ? QStringLiteral("已收 %1 字节 · %2 ms 前").arg(totalBytes_).arg(
              std::chrono::duration_cast<Milliseconds>(Clock::now() - *lastRead_).count())
        : QStringLiteral("等待字节");
    return QStringLiteral("%1 已打开 · %2").arg(description_, recent);
}

bool ControllerMonitor::validFrame() const
{
    return online_ && relay_.fresh() && !relay_.reading().data.isEmpty();
}

QString ControllerMonitor::frameStatus() const
{
    if (!online_) {
        return QStringLiteral("帧头与帧尾均留空时，从连续报文识别。也可按固件填写。");
    }
    if (!binaryPort_) {
        return QStringLiteral("仅观察原始字节。BoardLink 需要 8 数据位。");
    }
    const auto markers = relay_.markers();
    if (!markers) {
        return QStringLiteral("正在识别帧头尾 · 需连续 %1 帧且序号递增。若一直无结果，请核对串口参数或手填头尾。")
            .arg(protocol::BoardLinkParser::identificationFrames);
    }

    const auto &r = relay_.reading();
    QString summary = QStringLiteral("%1头 %2 / 尾 %3 · 有效 %4 · 错帧 %5 · 重复 %6 · 跳号 %7")
        .arg(autoDetect_ ? QStringLiteral("识别到") : QStringLiteral("已指定"))
        .arg(hexByte(markers->header), hexByte(markers->tail))
        .arg(r.frames).arg(r.malformed).arg(r.duplicates).arg(r.sequenceJumps);
    if (r.oversized) {
        summary += QStringLiteral(" · 超长 %1（最近 %2 字节，上限 %3）")
            .arg(r.oversized).arg(r.lastOversizedBytes).arg(domain::customControlMaxDataBytes);
    }
    return summary;
}

QString ControllerMonitor::dataPreview() const
{
    if (!online_) {
        return {};
    }
    if (validFrame()) {
        const auto &r = relay_.reading();
        return QStringLiteral("序号 %1 · 数据 %2 字节   %3")
            .arg(r.sequence).arg(r.data.size()).arg(QString::fromLatin1(r.data.toHex(' ').toUpper()));
    }
    if (!rawPreview_.isEmpty()) {
        return QStringLiteral("无有效新帧 · 串口末段   %1")
            .arg(QString::fromLatin1(rawPreview_.toHex(' ').toUpper()));
    }
    return QStringLiteral("等待控制器发送");
}

bool ControllerMonitor::canForward() const
{
    return validFrame() && !forwarding() && relay_.blockedReason().isEmpty();
}

QString ControllerMonitor::forwardStatus() const
{
    if (!online_) {
        return QStringLiteral("转发关闭 · 仅发送已核对的 1～%1 字节数据段").arg(domain::customControlMaxDataBytes);
    }
    const auto &r = relay_.reading();
    QString detail;
    if (forwarding()) {
        detail = QStringLiteral("已启用 · 等待新帧");
        if (!r.lastError.isEmpty()) {
            detail = QStringLiteral("最近一次未提交 · ") + r.lastError;
        } else if (r.submitted) {
            detail = QStringLiteral("转发中 · 机端接收与执行待核");
        }
    } else {
        detail = r.stoppedReason.isEmpty() ? QStringLiteral("只读") : r.stoppedReason;
        const auto reason = relay_.blockedReason();
        detail += QStringLiteral(" · ") + (!reason.isEmpty() ? reason : !startError_.isEmpty()
            ? startError_ : QStringLiteral("请核对帧头尾和数据后启用"));
    }
    if (r.submitted || r.refused) {
        detail += QStringLiteral(" · 已交 MQTT %1 · 拒绝 %2").arg(r.submitted).arg(r.refused);
    }
    return detail;
}

void ControllerMonitor::open(const QString &name, const QString &baud, int dataBits,
                             const QString &parity, int stopBits)
{
    openBoardLink(name, baud, dataBits, parity, stopBits, {}, {}, QString::number(defaultTimeoutMs()));
}

void ControllerMonitor::openBoardLink(const QString &name, const QString &baud, int dataBits,
                                      const QString &parity, int stopBits, const QString &header,
                                      const QString &tail, const QString &timeoutMs)
{
    if (busy_) {
        return;
    }
    if (!session_.active() || !domain::isHeavySeat(session_.seat(), session_.robotId())) {
        finish(QStringLiteral("请先连接重装工作台。"));
        return;
    }
    const auto portName = name.trimmed().toUpper();
    const auto settings = serialSettings(portName, baud, dataBits, parity, stopBits);
    if (!settings) {
        finish(QStringLiteral("请填写 COM 号、实际波特率及校验位 N、O 或 E。"));
        return;
    }
    const int timeout = timeoutMs.trimmed().toInt();
    if (timeout <= 0) {
        finish(QStringLiteral("请填有效帧超时毫秒数，须为正整数。"));
        return;
    }

    std::optional<protocol::BoardLinkMarkers> markers;
    if (!header.trimmed().isEmpty() || !tail.trimmed().isEmpty()) {
        const auto first = markerByte(header);
        const auto last = markerByte(tail);
        if (!first || !last) {
            finish(QStringLiteral("帧头和帧尾需各填两位十六进制数，或同时留空自动识别。"));
            return;
        }
        markers = protocol::BoardLinkMarkers{*first, *last};
    }

    relay_.reset(markers, Milliseconds(timeout));
    binaryPort_ = dataBits == 8;
    autoDetect_ = !markers;
    settings_ = {{"name", portName}, {"baud", QString::number(settings->baudRate)},
                 {"dataBits", dataBits}, {"parity", parity}, {"stopBits", stopBits},
                 {"header", header.trimmed()}, {"tail", tail.trimmed()}, {"timeoutMs", timeout}};
    description_ = QStringLiteral("%1 · %2 · %3%4%5").arg(portName).arg(settings->baudRate)
        .arg(dataBits).arg(parity).arg(stopBits);
    detail_ = QStringLiteral("正在打开 %1").arg(description_);
    busy_ = true;
    emit settingsChanged();
    if (const auto error = port_.start(*settings); !error.isEmpty()) {
        finish(error);
        return;
    }
    emit changed();
}

void ControllerMonitor::startForwarding()
{
    if (online_ && binaryPort_ && !forwarding()) {
        startError_ = relay_.start();
        emit changed();
    }
}

void ControllerMonitor::stopForwarding()
{
    relay_.stop();
    startError_.clear();
    emit changed();
}

void ControllerMonitor::close()
{
    if (!busy_ || closing_) {
        return;
    }
    relay_.stop();
    online_ = false;
    closing_ = true;
    update_.stop();
    detail_ = QStringLiteral("正在关闭串口");
    port_.stop();
    emit changed();
}

void ControllerMonitor::finish(const QString &error)
{
    update_.stop();
    relay_.reset({}, Milliseconds::zero());
    totalBytes_ = 0;
    lastRead_.reset();
    rawPreview_.clear();
    startError_.clear();
    busy_ = online_ = closing_ = false;
    detail_ = error.isEmpty() ? QStringLiteral("串口已关闭") : error;
    emit changed();
}

} // namespace rm27::presentation
