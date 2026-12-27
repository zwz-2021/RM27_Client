#include "ClientViewModel.h"

#include "DisplayText.h"

#include <QStringList>
#include <algorithm>
#include <utility>

namespace rm27::presentation {

ClientViewModel::ClientViewModel(application::ClientSession &session,
                               std::optional<domain::RunMode> mode,
                               QString startupError, QString logPath, QObject *parent, bool simulationPreview)
    : QObject(parent), session_(session), mode_(mode), simulationPreview_(simulationPreview),
      startupError_(std::move(startupError)), logPath_(std::move(logPath))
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
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::topicStatesChanged);
    connect(&session_, &application::ClientSession::diagnosticChanged,
            this, &ClientViewModel::diagnosticChanged);
    connect(&session_, &application::ClientSession::identityChanged,
            this, &ClientViewModel::identityChanged);
    connect(&session_, &application::ClientSession::actionFeedbackChanged,
            this, &ClientViewModel::actionFeedbackChanged);
    constexpr int packetAgeRefreshMs = 200;
    udpPacketAgeRefresh_.setInterval(packetAgeRefreshMs);
    connect(&udpPacketAgeRefresh_, &QTimer::timeout, this, &ClientViewModel::udpPacketAgeChanged);
    bindOperatorState();

    // 身份或报文变化时重新判读，并在首屏加载前按当前会话初始化一次。
    const auto bindReading = [this](void (ClientViewModel::*refresh)()) {
        connect(this, &ClientViewModel::basicStateChanged, this, refresh);
        connect(this, &ClientViewModel::identityChanged, this, refresh);
        (this->*refresh)();
    };
    bindReading(&ClientViewModel::refreshPerformanceReading);
    bindReading(&ClientViewModel::refreshTechCoreReading);
    bindReading(&ClientViewModel::refreshSentryReading);
    bindReading(&ClientViewModel::refreshDartReading);
    bindReading(&ClientViewModel::refreshSentryResultReading);
    bindReading(&ClientViewModel::refreshRuneReading);

    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::udpChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::udpPacketAgeChanged, this, &ClientViewModel::refreshSelfCheck);
    refreshSelfCheck();
}

} // namespace rm27::presentation
