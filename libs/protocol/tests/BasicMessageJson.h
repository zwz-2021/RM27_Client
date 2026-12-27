#pragma once

#include "domain/BasicData.h"
#include <QJsonObject>

namespace rm27::protocol::test {

// 按检查工具的 JSON 格式输出已上报字段。缺失保留为空缺，显式零值不能丢失。
QJsonObject basicMessageJson(const domain::BasicMessage &message);
QString staticRoleName(const domain::RobotStaticData &message);

} // namespace rm27::protocol::test
