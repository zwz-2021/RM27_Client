#pragma once

#include "domain/RunMode.h"

#include <QJsonObject>
#include <QString>

#include <optional>

namespace rm27::application {
class ClientSession;
}

namespace rm27::video {
struct UdpVideoStatus;
}

namespace rm27::client {

inline constexpr qsizetype MaxLinkSnapshotBytes = 32 * 1024;

// 在会话所属线程采样。各环节用自己的时钟，跨线程数据不保证同一时刻。
// 只导出状态和计数，返回独立副本，不包含地址、报文内容、编号、路径或诊断原文。
QJsonObject captureLinkDiagnostics(const application::ClientSession &session,
    std::optional<domain::RunMode> mode, const video::UdpVideoStatus &udp,
    const QJsonObject &decode, bool operatorVideoEnabled = false);

struct SnapshotSaveResult {
    bool success = false;
    QString path;
    QString error;
};

// 可将路径和快照副本交给后台写入。返回绝对路径和错误原因，失败保留上次文件。
// 大小限制按缩进后的 UTF-8 字节计算，超过 32 KiB 不写入。
SnapshotSaveResult saveLinkDiagnostics(const QString &path, const QJsonObject &snapshot);

} // namespace rm27::client
