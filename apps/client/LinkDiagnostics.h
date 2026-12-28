#pragma once

#include "domain/RunMode.h"
#include "video/VideoReceiveHealth.h"

#include <QJsonObject>
#include <QString>
#include <QVariantMap>

#include <optional>

namespace rm27::application {
class ClientSession;
}

namespace rm27::video {
struct UdpVideoStatus;
}

namespace rm27::client {

inline constexpr qsizetype MaxLinkSnapshotBytes = 32 * 1024;
inline constexpr qsizetype MaxLinkSeriesBytes = 256 * 1024;

// 在会话所属线程采样。各环节用自己的时钟，跨线程数据不保证同一时刻。
// 只导出状态和计数，返回独立副本，不包含地址、报文内容、编号、路径或诊断原文。
QJsonObject captureLinkDiagnostics(const application::ClientSession &session,
    std::optional<domain::RunMode> mode, const video::UdpVideoStatus &udp,
    const QJsonObject &decode, bool operatorVideoEnabled = false);

// 仅 UI 按需读取。udp、assembly、decode 沿用诊断文件字段，额外区分控件交付时效。
// 计数为无符号十进制串，年龄为本机毫秒。未取得样本时不补零。
QVariantMap captureVideoReading(const video::UdpVideoStatus &udp, const QJsonObject &decode,
                                video::VideoDeliveryState delivery);

struct SnapshotSaveResult {
    bool success = false;
    QString path;
    QString error;
};

// 可将路径和快照副本交给后台写入。返回绝对路径和错误原因，失败保留上次文件。
// 大小限制按缩进后的 UTF-8 字节计算，超过 32 KiB 不写入。
SnapshotSaveResult saveLinkDiagnostics(const QString &path, const QJsonObject &snapshot);

// 短段独立保存，最多保留 256 KiB。只写脱敏采样，不改原有快照格式。
SnapshotSaveResult saveLinkSeries(const QString &path, const QJsonObject &series);

} // namespace rm27::client
