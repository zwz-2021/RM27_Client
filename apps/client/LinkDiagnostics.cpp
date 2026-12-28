#include "LinkDiagnostics.h"

#include "application/SessionTopics.h"
#include "domain/VideoAccess.h"
#include "presentation/ConnectionNames.h"
#include "video/UdpVideoStatus.h"

#include <QDateTime>
#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QSaveFile>
#include <QStringList>

#include <cmath>
#include <limits>

namespace rm27::client {
namespace {

QString udpStateName(video::UdpVideoState state)
{
    switch (state) {
    case video::UdpVideoState::Stopped: return QStringLiteral("stopped");
    case video::UdpVideoState::Bound: return QStringLiteral("bound");
    case video::UdpVideoState::BindFailed: return QStringLiteral("bind_failed");
    case video::UdpVideoState::ReadFailed: return QStringLiteral("read_failed");
    }
    return QStringLiteral("not_available");
}

QJsonValue count(quint64 value, bool available = true)
{
    // 用十进制字符串保留 64 位计数，避免 JSON 读取方转为双精度时丢掉低位。
    return available ? QJsonValue(QString::number(value)) : QJsonValue(QJsonValue::Null);
}

QJsonObject mqttFields(const application::ClientSession &session, bool available)
{
    QJsonObject topics;
    const auto append = [&](const QString &topic, const auto &sample) {
        const auto stale = sample.value ? QJsonValue(sample.stale) : QJsonValue(QJsonValue::Null);
        topics.insert(topic, QJsonObject{{"received", sample.value.has_value()}, {"stale", stale}});
    };
    using Scope = application::TopicScope;
    application::visitSessionTopics(session, available ? Scope::ForSeat : Scope::Common, append);
    return {
        {"state", available ? presentation::connectionName(session.connectionState()) : QStringLiteral("not_available")},
        {"diagnostic_present", available && !session.diagnostic().isEmpty()},
        {"topics", topics}
    };
}

QJsonValue checkedCount(const QJsonValue &value)
{
    // 只接受解码器约定的无符号十进制串，不接受符号、空格、指数或溢出值。
    constexpr int maxDigits = std::numeric_limits<quint64>::digits10 + 1;
    const auto text = value.toString();
    if (text.isEmpty() || text.size() > maxDigits) {
        return QJsonValue::Null;
    }
    for (const auto digit : text) {
        if (digit < u'0' || digit > u'9') {
            return QJsonValue::Null;
        }
    }
    bool inRange = false;
    text.toULongLong(&inRange);
    return inRange ? value : QJsonValue(QJsonValue::Null);
}

QJsonValue checkedSize(const QJsonValue &value)
{
    const double size = value.toDouble(-1);
    if (!std::isfinite(size) || size < 0 || size > std::numeric_limits<qint32>::max() || std::floor(size) != size) {
        return QJsonValue::Null;
    }
    return value;
}

QJsonObject decodeFields(const QJsonObject &input)
{
    QJsonObject result;
    // 逐项允许已知字段，不透传解码端附带的地址、错误原文或载荷。
    static const QStringList states{"not_available", "stopped", "waiting", "playing", "stale", "error"};
    const QString state = input.value("state").toString();
    result.insert("state", states.contains(state) ? state : QStringLiteral("not_available"));
    static const QStringList phases{"idle", "waiting_for_picture", "decoding"};
    const QString phase = input.value("phase").toString();
    result.insert("phase", phases.contains(phase) ? QJsonValue(phase) : QJsonValue(QJsonValue::Null));
    for (const auto &key : {"decoded_frames_total", "decoded_frames_last_second",
                           "presented_frames_last_second", "dropped_frames_total", "other_source_frames_total"}) {
        const QLatin1String name(key);
        result.insert(name, checkedCount(input.value(name)));
    }
    for (const auto &key : {"pending_frames", "pending_bytes", "width", "height"}) {
        const QLatin1String name(key);
        result.insert(name, checkedSize(input.value(name)));
    }
    for (const auto &key : {"has_frame", "frame_stale", "sink_attached", "error_present", "diagnostic_present"}) {
        const auto value = input.value(QLatin1String(key));
        result.insert(QLatin1String(key), value.isBool() ? value : QJsonValue(QJsonValue::Null));
    }
    return result;
}

QJsonObject udpFields(const video::UdpVideoStatus &udp, bool available)
{
    const bool bound = available && udp.state == video::UdpVideoState::Bound;
    const bool hasHeader = available && udp.lastHeader.has_value();
    QJsonValue header = QJsonValue::Null;
    if (hasHeader) {
        header = QJsonObject{
            {"frame_id", udp.lastHeader->frameId},
            {"fragment_index", udp.lastHeader->fragmentIndex},
            {"frame_bytes", static_cast<qint64>(udp.lastHeader->frameBytes)}
        };
    }
    const auto ageMs = available && udp.lastValidPacketAt.isValid()
        ? QJsonValue(udp.lastValidPacketAt.elapsed()) : QJsonValue(QJsonValue::Null);
    return {
        {"state", available ? udpStateName(udp.state) : QStringLiteral("not_available")},
        {"error_present", available && !udp.error.isEmpty()},
        {"valid_packets_total", count(udp.validPackets, available)},
        {"valid_packets_last_second", count(udp.validPacketsLastSecond, bound)},
        {"short_packets_total", count(udp.shortPackets, available)},
        {"oversized_packets_total", count(udp.oversizedPackets, available)},
        {"empty_payload_packets_total", count(udp.emptyPayloadPackets, available)},
        {"inconsistent_frame_packets_total", count(udp.inconsistentFramePackets, available)},
        {"last_valid_packet_age_ms", ageMs},
        {"last_packet_bytes", hasHeader ? QJsonValue(udp.lastPacketBytes) : QJsonValue(QJsonValue::Null)},
        {"last_header", header}
    };
}

QJsonObject assemblyFields(const video::UdpVideoStatus &udp, bool available)
{
    const bool bound = available && udp.state == video::UdpVideoState::Bound;
    const auto &stats = udp.assembly;
    QJsonValue frame = QJsonValue::Null;
    if (available && udp.lastFrame) {
        frame = QJsonObject{
            {"frame_id", udp.lastFrame->frameId},
            {"bytes", static_cast<qint64>(udp.lastFrame->bytes)}
        };
    }
    return {
        {"state", available ? udpStateName(udp.state) : QStringLiteral("not_available")},
        {"completed_frames_total", count(stats.completedFrames, available)},
        {"completed_frames_last_second", count(udp.completedFramesLastSecond, bound)},
        {"timeout_frames_total", count(stats.timeoutFrames, available)},
        {"conflict_frames_total", count(stats.conflictFrames, available)},
        {"limit_frames_total", count(stats.limitFrames, available)},
        {"duplicate_fragments_total", count(stats.duplicateFragments, available)},
        {"ignored_late_fragments_total", count(stats.ignoredLateFragments, available)},
        {"pending_frames", available ? QJsonValue(stats.pendingFrames) : QJsonValue(QJsonValue::Null)},
        {"buffered_bytes", available ? QJsonValue(stats.bufferedBytes) : QJsonValue(QJsonValue::Null)},
        {"buffered_fragments", available ? QJsonValue(stats.bufferedFragments) : QJsonValue(QJsonValue::Null)},
        {"last_frame", frame}
    };
}

QString deliveryName(video::VideoDeliveryState state)
{
    using State = video::VideoDeliveryState;
    switch (state) {
    case State::Detached: return QStringLiteral("detached");
    case State::Waiting: return QStringLiteral("waiting");
    case State::Fresh: return QStringLiteral("fresh");
    case State::Stale: return QStringLiteral("stale");
    }
    return QStringLiteral("not_available");
}

QJsonObject snapshotSemantics()
{
    // 保留文件格式第 1 版的时基、单位和空值定义。
    return {
        {"scope", "single_local_status_snapshot"},
        {"sampling", "owner-thread capture; decoder status is a thread-safe sample, not an atomic cross-thread event"},
        {"clock", "local wall clock for sample time; local monotonic clocks for ages and rates"},
        {"rate_window_ms", 1000},
        {"rate_window", "events in the preceding 1000 ms; events aged 1000 ms are excluded"},
        {"counts", "unsigned 64-bit counts use decimal strings; session counters reset on stop/start"},
        {"units", "packet counts, frame counts, bytes, milliseconds, pixel dimensions"},
        {"null", "not received or unavailable; see state and received fields; zero is a measured count"},
        {"mqtt_samples", "accepted samples in this session; stale uses the existing local freshness policy"},
        {"presentation", "first delivery of a new valid frame to the video sink; not screen refresh or end-to-end latency"},
        {"contents", "status only; no images, payloads, addresses, identity IDs, paths or free text errors"}
    };
}

} // namespace

QJsonObject captureLinkDiagnostics(const application::ClientSession &session,
    std::optional<domain::RunMode> mode, const video::UdpVideoStatus &udp,
    const QJsonObject &decode, bool operatorVideoEnabled)
{
    const auto sampled = QDateTime::currentDateTime();
    const bool mqttAvailable = mode && *mode != domain::RunMode::Preview;
    const bool udpAvailable = domain::receivesVideo(session.seat(), mode, operatorVideoEnabled);
    return {
        {"schema_version", 1},
        {"sampled_at_local", sampled.toOffsetFromUtc(sampled.offsetFromUtc()).toString(Qt::ISODateWithMs)},
        {"sampled_at_utc", sampled.toUTC().toString(Qt::ISODateWithMs)},
        {"semantics", snapshotSemantics()},
        {"session", QJsonObject{
            {"active", session.active()}, {"mode", presentation::modeName(mode)}, {"seat", presentation::seatName(session.seat())}
        }},
        {"mqtt", mqttFields(session, mqttAvailable)},
        {"udp", udpFields(udp, udpAvailable)},
        {"assembly", assemblyFields(udp, udpAvailable)},
        {"decode", decodeFields(udpAvailable ? decode : QJsonObject{})}
    };
}

QVariantMap captureVideoReading(const video::UdpVideoStatus &udp, const QJsonObject &decode,
                                video::VideoDeliveryState delivery)
{
    // 三段与文件导出共用白名单。控件交付与解码时效独立，不能将帧数当作屏幕刷新次数。
    QVariantMap result{
        {QStringLiteral("udp"), udpFields(udp, true).toVariantMap()},
        {QStringLiteral("assembly"), assemblyFields(udp, true).toVariantMap()},
        {QStringLiteral("decode"), decodeFields(decode).toVariantMap()},
        {QStringLiteral("delivery"), deliveryName(delivery)},
        {QStringLiteral("freshnessMs"), video::VideoFreshnessMs}
    };
    if (udp.lastCompletedFrameAt.isValid()) {
        result.insert(QStringLiteral("lastFrameAgeMs"), udp.lastCompletedFrameAt.elapsed());
    }
    return result;
}

namespace {

SnapshotSaveResult saveDocument(const QString &path, const QJsonObject &document, qsizetype limitBytes)
{
    const auto target = QFileInfo(path).absoluteFilePath();
    const auto failure = [&target](const QString &error) {
        return SnapshotSaveResult{false, target, error};
    };
    const auto contents = QJsonDocument(document).toJson(QJsonDocument::Indented);
    if (contents.size() > limitBytes) {
        return failure(QStringLiteral("快照超过 %1 KiB 上限，未写入。").arg(limitBytes / 1024));
    }
    if (path.isEmpty() || !QDir().mkpath(QFileInfo(target).absolutePath())) {
        return failure(QStringLiteral("无法创建快照目录，请检查路径和写入权限。"));
    }

    // 禁用原地写入回退，磁盘满或提交失败时保留上一次成功的快照。
    QSaveFile file(target);
    file.setDirectWriteFallback(false);
    if (!file.open(QIODevice::WriteOnly)) {
        return failure(QStringLiteral("无法打开快照文件：%1").arg(file.errorString()));
    }
    if (file.write(contents) != contents.size()) {
        const auto error = file.errorString();
        file.cancelWriting();
        return failure(QStringLiteral("无法完整写入快照：%1").arg(error));
    }
    if (!file.commit()) {
        return failure(QStringLiteral("无法保存快照，原文件保持不变：%1").arg(file.errorString()));
    }
    return {true, target, {}};
}

} // namespace

SnapshotSaveResult saveLinkDiagnostics(const QString &path, const QJsonObject &snapshot)
{
    return saveDocument(path, snapshot, MaxLinkSnapshotBytes);
}

SnapshotSaveResult saveLinkSeries(const QString &path, const QJsonObject &series)
{
    return saveDocument(path, series, MaxLinkSeriesBytes);
}

} // namespace rm27::client
