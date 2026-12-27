#pragma once

#include "domain/EventData.h"

#include <QByteArray>
#include <QString>

namespace rm27::wire {
class Event;
}

namespace rm27::protocol::detail {

// 先检查生成消息丢到未知字段集的错误线型，再按事件号解释参数。
// 同步借用入参，成功返回空串，失败时提供有界的原值诊断。
QString checkEventFields(const wire::Event &event, const QByteArray &payload);
QString validateEvent(const domain::EventData &value);

} // namespace rm27::protocol::detail
