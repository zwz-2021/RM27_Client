#include "ClientViewModel.h"

#include "DisplayText.h"

#include <utility>

namespace rm27::presentation {

ClientViewModel::ClientViewModel(application::ClientSession &session,
                                 std::optional<domain::RunMode> mode,
                                 QString startupError, QString logPath, QObject *parent, bool operatorVideoEnabled)
    : QObject(parent), session_(session), mode_(mode), operatorVideoEnabled_(operatorVideoEnabled),
      startupError_(std::move(startupError)), logPath_(std::move(logPath))
{
    // Qt 同线程信号按连接顺序调用。先准备主题与分席数据，再由自检读取本轮状态。
    bindSessionSignals();
    constexpr int packetAgeRefreshMs = 200;
    udpPacketAgeRefresh_.setInterval(packetAgeRefreshMs);
    connect(&udpPacketAgeRefresh_, &QTimer::timeout, this, &ClientViewModel::udpPacketAgeChanged);
    bindSeatReadings();
    bindSelfCheck();
}

void ClientViewModel::bindSessionSignals()
{
    connect(&session_, &application::ClientSession::stateChanged,
            this, &ClientViewModel::stateChanged);
    connect(&session_, &application::ClientSession::snapshotChanged,
            this, &ClientViewModel::snapshotChanged);
    connect(&session_, &application::ClientSession::basicStateChanged,
            this, &ClientViewModel::basicStateChanged);
    // 先刷新模块行，再让自检和外部观察者读取，避免拿到上次身份的模块。
    connect(this, &ClientViewModel::topicStatesChanged, this, &ClientViewModel::refreshOverviewRows);
    refreshOverviewRows();
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::topicStatesChanged);
    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::topicStatesChanged);
    connect(&session_, &application::ClientSession::subscriptionsChanged, this, &ClientViewModel::topicStatesChanged);
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::topicStatesChanged);
    // 只在触发消息到达或清空时通知。相同内容可在同一毫秒到达，不能用时间戳去重。
    const auto bindNotice = [this](auto counter, auto signal) {
        connect(this, &ClientViewModel::basicStateChanged, this,
                [this, counter, signal, previous = session_.basicState().*counter]() mutable {
            const auto current = session_.basicState().*counter;
            if (previous != current) {
                previous = current;
                (this->*signal)();
            }
        });
    };
    bindNotice(&domain::BasicState::eventCount, &ClientViewModel::eventReadingChanged);
    bindNotice(&domain::BasicState::penaltySequence, &ClientViewModel::penaltyReadingChanged);
    // 原始流逐包通知，等长的内容也可能变化。长度摘要和主题列表仍仅在变化时更新。
    connect(&session_, &application::ClientSession::customByteBlockChanged,
            this, &ClientViewModel::customByteReadingChanged);
    connect(&session_, &application::ClientSession::customByteBlockChanged, this,
            [this, previous = status(session_.basicState().customByteBlock),
             lastSummary = customByteSummary()]() mutable {
        const auto current = status(session_.basicState().customByteBlock);
        if (current != previous) {
            previous = current;
            emit topicStatesChanged();
        }
        const auto summary = customByteSummary();
        if (summary != lastSummary) {
            lastSummary = summary;
            emit customByteSummaryChanged();
        }
    });
    connect(&session_, &application::ClientSession::diagnosticChanged,
            this, &ClientViewModel::diagnosticChanged);
    connect(&session_, &application::ClientSession::identityChanged,
            this, &ClientViewModel::identityChanged);
    connect(&session_, &application::ClientSession::actionFeedbackChanged,
            this, &ClientViewModel::actionFeedbackChanged);
}

void ClientViewModel::bindSeatReadings()
{
    // 身份或报文变化时重新判读，并在首屏加载前按当前会话初始化一次。
    const auto bindReading = [this](void (ClientViewModel::*refresh)()) {
        connect(this, &ClientViewModel::basicStateChanged, this, refresh);
        connect(this, &ClientViewModel::identityChanged, this, refresh);
        (this->*refresh)();
    };
    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshSessionReading);
    bindReading(&ClientViewModel::refreshSessionReading);
    connect(this, &ClientViewModel::commandsChanged, this, [this] {
        if (commanderSeat()) {
            refreshSessionReading();
        }
    });
    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshSessionNotices);
    bindReading(&ClientViewModel::refreshSessionNotices);
    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshFieldView);
    bindReading(&ClientViewModel::refreshFieldView);
    bindReading(&ClientViewModel::refreshBuffRows);
    bindOperatorState();
    bindReading(&ClientViewModel::refreshPerformanceReading);
    bindReading(&ClientViewModel::refreshTechCoreReading);
    bindReading(&ClientViewModel::refreshSentryReading);
    connect(this, &ClientViewModel::commandsChanged, this, &ClientViewModel::refreshSentryReading);
    bindReading(&ClientViewModel::refreshDartReading);
    bindReading(&ClientViewModel::refreshSentryResultReading);
    bindReading(&ClientViewModel::refreshRuneReading);
}

void ClientViewModel::bindSelfCheck()
{
    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::udpChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::udpPacketAgeChanged, this, &ClientViewModel::refreshSelfCheck);
    refreshSelfCheck();
}

} // namespace rm27::presentation
