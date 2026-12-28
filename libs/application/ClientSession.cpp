#include "ClientSession.h"

#include <algorithm>
#include <atomic>
#include <utility>

namespace rm27::application {

quint64 ClientSession::nextLocalId()
{
    // 草稿和回执会传给 UI。进程内统一分配，避免重新选同一台机器后旧编号碰巧命中。
    static std::atomic<quint64> next{1};
    return next.fetch_add(1, std::memory_order_relaxed);
}

ClientSession::ClientSession(IDataSource &source, QObject *parent)
    : QObject(parent), source_(source)
{
    qRegisterMetaType<domain::ClientSnapshot>();
    qRegisterMetaType<domain::ConnectionState>();
    qRegisterMetaType<domain::BasicMessage>();
    // 写出时钟由数据源持有，跨重连仍按上一包的实际写出时间限频。
    if (const auto writes = source_.controlWriteClock()) {
        heavyControlInput_.setReceiver([this](const QByteArray &data) {
            submitHeavyControl(data);
        }, writes);
    }

    constexpr int freshnessPollMs = 250;
    freshnessTimer_.setInterval(freshnessPollMs);
    connect(&freshnessTimer_, &QTimer::timeout, this, &ClientSession::refreshFreshness);
    connect(&source_, &IDataSource::uplinkFinished, this, &ClientSession::acceptCommandReceipt);
    connect(&source_, &IDataSource::connectionChanged, this, &ClientSession::acceptConnectionState);
    connect(&source_, &IDataSource::subscriptionsChanged, this, [this](const SubscriptionReplies &replies) {
        if (active_ && connectionState_ == domain::ConnectionState::Subscribing) {
            subscriptionReplies_ = replies;
            emit subscriptionsChanged();
        }
    });
    connect(&source_, &IDataSource::basicMessageReceived, this, &ClientSession::acceptBasicMessage);
    connect(&source_, &IDataSource::snapshotReceived, this, &ClientSession::acceptSnapshot);
    connect(&source_, &IDataSource::diagnosticReceived, this, [this](const QString &detail) {
        if (active_) {
            setDiagnostic(detail);
        }
    });
}

bool ClientSession::hasDeniedSubscriptions() const
{
    return std::any_of(subscriptionReplies_.cbegin(), subscriptionReplies_.cend(), [](const auto &reply) {
        return reply.state == SubscriptionReply::State::Denied;
    });
}

void ClientSession::acceptConnectionState(domain::ConnectionState state, const QString &detail)
{
    if (!active_) {
        return;
    }
    connectionState_ = state;
    connectionDetail_ = detail;
    using State = domain::ConnectionState;
    switch (state) {
    case State::RetryWaiting:
        // 仍在同一次启动中，但下一条连接必须重新取得身份、报文和操作条件。
        clearSessionData();
        break;
    case State::Unavailable:
    case State::Disconnected:
        active_ = false;
        freshnessTimer_.stop();
        clearSessionData();
        break;
    case State::Connecting:
        subscriptionReplies_.clear();
        heavyControlInput_.clear();
        setActionFeedback({});
        break;
    case State::Subscribing:
        heavyControlInput_.clear();
        break;
    case State::Connected:
        break;
    }
    emit stateChanged();
}

void ClientSession::acceptSnapshot(const domain::ClientSnapshot &snapshot)
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected) {
        return;
    }
    snapshot_ = snapshot;
    hasSnapshot_ = true;
    emit snapshotChanged();
}

ClientSession::~ClientSession()
{
    stop();
}

void ClientSession::start()
{
    if (active_ || retired_) {
        return;
    }
    receiveClock_.start();
    freshnessTimer_.start();
    active_ = true;
    connectionState_ = domain::ConnectionState::Connecting;
    connectionDetail_ = QStringLiteral("正在启动数据源……");
    const auto generation = clearSessionData();
    emit stateChanged();
    // 同步槽可能已停止或重启会话，旧的启动请求不能再调用数据源。
    if (active_ && generation == dataGeneration_) {
        source_.start();
    }
}

void ClientSession::retire()
{
    if (retired_) {
        return;
    }
    // stop 会同步通知多个观察者。先封住重入和旧许可，再清输入、回执和网络。
    retired_ = true;
    permissions_ = {};
    permissionCheck_ = {};
    stop();
    discardOperatorDrafts();
    emit identityChanged();
}

void ClientSession::stop()
{
    if (!active_ && connectionState_ == domain::ConnectionState::Disconnected
        && !hasSnapshot_) {
        setActionFeedback({});
        return;
    }

    // 先关闭接收入口，避免 stop() 期间的数据回写。
    active_ = false;
    freshnessTimer_.stop();
    connectionState_ = domain::ConnectionState::Disconnected;
    connectionDetail_ = QStringLiteral("数据源已停止。");
    heavyControlInput_.clear();
    source_.stop();
    clearSessionData();
    emit stateChanged();
}

quint64 ClientSession::clearSessionData()
{
    const auto generation = ++dataGeneration_;
    if (connectionState_ == domain::ConnectionState::RetryWaiting) {
        // 失败提示保留到下一次尝试。成功回执绝不跨连接复用。
        subscriptionReplies_.removeIf([](auto entry) {
            return entry.value().state == SubscriptionReply::State::Granted;
        });
    } else {
        subscriptionReplies_.clear();
    }
    clearCommands();
    heavyControlInput_.clear();
    // 先清完所有状态，再通知同步槽，避免观察到新连接与旧读数混在一起。
    const bool notifySnapshot = hasSnapshot_;
    const bool notifyDiagnostic = !diagnostic_.isEmpty();
    const bool notifyAction = !actionFeedback_.isEmpty();
    hasSnapshot_ = false;
    snapshot_ = {};
    basicState_ = {};
    lastKnownRound_.reset();
    staticFromCurrentRound_ = false;
    inControlCountdown_ = false;
    observedDead_ = false;
    rejectedRobotStatic_.reset();
    diagnostic_.clear();
    actionFeedback_.clear();
    emit basicStateChanged();
    notifySampleChanges(generation, false);
    if (notifySnapshot) {
        emit snapshotChanged();
    }
    if (notifyDiagnostic) {
        emit diagnosticChanged();
    }
    if (notifyAction) {
        emit actionFeedbackChanged();
    }
    return generation;
}

void ClientSession::notifySampleChanges(quint64 generation, bool readingsChanged, bool blockUpdated)
{
    // 清除与通知之间可能发生重连。按上次已通知的值决定是否补一次字节块清空通知。
    if (generation != dataGeneration_) {
        return;
    }
    const bool hasBlock = basicState_.customByteBlock.value.has_value();
    if (blockUpdated || hasBlock != announcedByteBlock_) {
        announcedByteBlock_ = hasBlock;
        emit customByteBlockChanged();
    }
    if (readingsChanged && generation == dataGeneration_) {
        emit basicStateChanged();
    }
}

void ClientSession::configureIdentity(int robotId, const QString &description, domain::OperatorSeat seat)
{
    configureAccess(robotId, description, seat, {});
}

void ClientSession::configureAccess(int robotId, const QString &description, domain::OperatorSeat seat,
                                    const domain::OperationGrants &permissions, std::function<bool()> permissionCheck)
{
    if (active_ || retired_) {
        return;
    }
    if (!permissionCheck_ && !permissionCheck && !permissionsExpired_ && robotId_ == robotId
        && sourceDescription_ == description && seat_ == seat && permissions_ == permissions) {
        return;
    }
    heavyControlInput_.clear();
    robotId_ = robotId;
    sourceDescription_ = description;
    seat_ = seat;
    permissions_ = permissions;
    permissionCheck_ = std::move(permissionCheck);
    permissionsExpired_ = false;
    setActionFeedback({});
    emit identityChanged();
}

void ClientSession::refreshPermissions()
{
    if (!permissionCheck_ || permissionCheck_()) {
        return;
    }
    // 失效只撤销后续发送，不删除已提交请求的回执，也不热加载新增许可。
    permissionsExpired_ = true;
    permissions_ = {};
    permissionCheck_ = {};
    heavyControlInput_.clear();
    draftGeneration_ = nextLocalId();
    // 提交过程中不重入界面。排队通知只要求界面重新读取当前会话。
    QMetaObject::invokeMethod(this, &ClientSession::identityChanged, Qt::QueuedConnection);
    QMetaObject::invokeMethod(this, &ClientSession::operatorDraftsDiscarded, Qt::QueuedConnection);
}

void ClientSession::setDiagnostic(const QString &detail)
{
    if (diagnostic_ == detail) {
        return;
    }
    diagnostic_ = detail;
    emit diagnosticChanged();
}

} // namespace rm27::application
