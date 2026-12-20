#pragma once

#include "MqttDataSource.h"
#include "application/ClientSession.h"
#include <chrono>
#include <functional>
#include <optional>

namespace rm27::transport {

// Built only into the isolated check. A single loopback connection supplies
// the session's status and carries any samples admitted by that same session.
class LocalHeavyControlSession final {
public:
    // An empty error indicates local Paho submission only.
    using OnSubmit = std::function<void(const QString &, const QByteArray &)>;
    LocalHeavyControlSession(int port, int robotId, domain::OperatorSeat seat, OnSubmit onSubmit);

    application::ClientSession &session() { return session_; }
    std::optional<std::chrono::steady_clock::time_point> lastWrite() const;
    // Query from the session thread while Qt has not processed the loss yet.
    bool transportConnected() const;

private:
    MqttDataSource source_;
    application::ClientSession session_{source_};
};

} // namespace rm27::transport
