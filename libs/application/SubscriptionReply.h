#pragma once

#include <QHash>
#include <QString>

namespace rm27::application {

// 单次连接的 SUBACK，不代表业务权限或收到过有效报文。grantedQos 仅在 Granted 时有效。
struct SubscriptionReply {
    enum class State { Pending, Granted, Denied, Failed };
    State state = State::Pending;
    int grantedQos = -1;
};

using SubscriptionReplies = QHash<QString, SubscriptionReply>;

} // namespace rm27::application
