#pragma once

#include <QString>
#include <QtGlobal>

namespace rm27::application {

// 分开记录传输与业务。相同状态只能记为观察到，不能据此声称是本机触发的结果。
enum class CommandDelivery { Idle, Submitted, Acknowledged, Failed };
enum class CommandObservation { None, Waiting, Observed, Confirmed, Rejected, Unknown };

struct CommandStatus {
    quint64 requestId = 0;
    qint64 submittedAtMs = 0; // 当前会话的单调时间
    CommandDelivery delivery = CommandDelivery::Idle;
    CommandObservation observation = CommandObservation::None;
    QString detail;
};

} // namespace rm27::application
