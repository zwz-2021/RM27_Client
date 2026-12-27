#pragma once

#include "domain/BasicData.h"

#include <QString>

namespace rm27::protocol::detail {

// 编码前和解码后共用的数据约束。只读消息，成功返回空串，失败返回首项错误。
// 对归属、时效和操作资格不作判断。
QString validateDownlink(const domain::BasicMessage &message);

} // namespace rm27::protocol::detail
