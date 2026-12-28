#pragma once

#include <QString>
#include <QtGlobal>
#include <optional>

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
    QString topic;
    quint32 commandId = 0; // 哨兵干预等带编号的指令。其他操作按许可项区分。
    std::optional<quint32> resultCode; // 只记录实际下发的原码，缺失与零分开。
    int delayRemainingSeconds = 0; // 从本地提交起估计，归零仍须等服务器同步。
};

} // namespace rm27::application
