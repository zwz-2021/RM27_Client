#pragma once

#include "AppConfig.h"

#include <QJsonObject>

namespace rm27::config::detail {

// 内部文件边界。读取成功时保留原 JSON 便于只改目标字段。校验失败也返回已读内容的版本。
ConfigResult readConfig(const QString &path, QJsonObject &object);

// 复用加载校验，持锁复核版本后原子替换。空版本仅用于创建新文件。
ConfigResult saveConfig(const QString &path, const QJsonObject &object, const QByteArray &expectedRevision);

} // namespace rm27::config::detail
