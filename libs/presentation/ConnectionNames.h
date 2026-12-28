#pragma once

#include "domain/ConnectionState.h"
#include "domain/OperatorSeat.h"
#include "domain/RunMode.h"

#include <QString>

namespace rm27::presentation {

// UI 与诊断 JSON 共用稳定的状态码。中文显示名称由各自的展示入口提供。
inline QString connectionName(domain::ConnectionState state)
{
    switch (state) {
    case domain::ConnectionState::Disconnected: return QStringLiteral("disconnected");
    case domain::ConnectionState::Connecting: return QStringLiteral("connecting");
    case domain::ConnectionState::Subscribing: return QStringLiteral("subscribing");
    case domain::ConnectionState::Connected: return QStringLiteral("connected");
    case domain::ConnectionState::RetryWaiting: return QStringLiteral("retry_waiting");
    case domain::ConnectionState::Unavailable: return QStringLiteral("unavailable");
    }
    return QStringLiteral("unavailable");
}

inline QString seatName(domain::OperatorSeat seat)
{
    switch (seat) {
    case domain::OperatorSeat::Heavy: return QStringLiteral("heavy");
    case domain::OperatorSeat::Commander: return QStringLiteral("commander");
    case domain::OperatorSeat::Infantry: return QStringLiteral("infantry");
    case domain::OperatorSeat::Unspecified: break;
    }
    return QStringLiteral("unspecified");
}

inline QString modeName(std::optional<domain::RunMode> mode)
{
    if (!mode) {
        return QStringLiteral("unavailable");
    }
    switch (*mode) {
    case domain::RunMode::Official: return QStringLiteral("official");
    case domain::RunMode::Simulation: return QStringLiteral("simulation");
    case domain::RunMode::Preview: return QStringLiteral("preview");
    }
    return QStringLiteral("unavailable");
}

} // namespace rm27::presentation
