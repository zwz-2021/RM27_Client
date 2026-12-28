#include "MqttDataSource.h"

#include "MqttConnection.h"
#include "application/HeavyControlWriteClock.h"
#include "protocol/BasicCodec.h"
#include "protocol/CommonCommandCodec.h"

#include <QHostAddress>
#include <QHostInfo>
#include <QPointer>
#include <QStringList>
#include <QThread>

#include <algorithm>
#include <utility>

namespace rm27::transport {
namespace {

constexpr int mailboxPollMs = 20;
constexpr int initialRetryMs = 500;
constexpr int maxRetryMs = 4000;

bool matchesCommand(domain::Operation action, const QString &topic)
{
    using Action = domain::Operation;
    switch (action) {
    case Action::Assembly: return topic == QLatin1String(protocol::assemblyCommandContract.name);
    case Action::RemoteHeal:
    case Action::RemoteAmmo17mm:
    case Action::RemoteAmmo42mm:
    case Action::Exchange17mm:
    case Action::Exchange42mm:
    case Action::ConfirmRespawn:
    case Action::ImmediateRespawn: return topic == QLatin1String(protocol::commonCommandContract.name);
    case Action::DartLaunch:
    case Action::DartGate:
    case Action::DartTarget: return topic == QLatin1String(protocol::dartCommandContract.name);
    case Action::MapClick: return topic == QLatin1String(protocol::mapClickCmdContract.name);
    case Action::SentryMode: return topic == QLatin1String(protocol::performanceCommandContract.name);
    case Action::SentryControl: return topic == QLatin1String(protocol::sentryCtrlCommandContract.name);
    default: return false;
    }
}

} // namespace

MqttDataSource::MqttDataSource(QString host, int port, int robotId, int connectTimeoutMs,
                             domain::OperatorSeat seat, QObject *parent)
    : IDataSource(parent), host_(std::move(host)), port_(port), robotId_(robotId), seat_(seat),
      timeoutMs_(connectTimeoutMs), poll_(this), retryTimer_(this),
      controlWrites_(std::make_shared<application::HeavyControlWriteClock>())
{
    poll_.setInterval(mailboxPollMs);
    connect(&poll_, &QTimer::timeout, this, &MqttDataSource::drain);
    retryTimer_.setSingleShot(true);
    retryTimer_.setTimerType(Qt::PreciseTimer);
    connect(&retryTimer_, &QTimer::timeout, this, &MqttDataSource::beginAttempt);
}

MqttDataSource::~MqttDataSource()
{
    releaseAttempt();
}

void MqttDataSource::setIdentityWhileStopped(int robotId, domain::OperatorSeat seat)
{
    Q_ASSERT(QThread::currentThread() == thread() && !active_);
    if (active_) {
        return;
    }
    robotId_ = robotId;
    seat_ = seat;
}

void MqttDataSource::start()
{
    Q_ASSERT(QThread::currentThread() == thread());
    if (active_) {
        return;
    }
    active_ = true;
    nextRetryMs_ = initialRetryMs;
    beginAttempt();
}

void MqttDataSource::beginAttempt()
{
    if (!active_ || connection_) {
        return;
    }
    const auto generation = generation_;
    connection_ = std::make_unique<MqttConnection>(seat_, robotId_, controlWrites_);
    const QPointer<MqttDataSource> alive(this);
    phaseClock_.start();
    poll_.start();
    emit connectionChanged(domain::ConnectionState::Connecting,
        QStringLiteral("正在连接 MQTT %1:%2，clientID=%3……").arg(host_).arg(port_).arg(robotId_));
    if (!alive || !active_ || generation != generation_) {
        return;
    }
    QHostAddress address(host_);
    if (!address.isNull()) {
        connectAddress(address.toString());
        return;
    }

    // 先由 Qt 异步解析。取消连接时，Paho 销毁过程不必等待系统 DNS。
    lookupId_ = QHostInfo::lookupHost(host_, this, [this, generation](const QHostInfo &info) {
        if (!active_ || generation_ != generation) {
            return;
        }
        lookupId_ = -1;
        const auto addresses = info.addresses();
        if (info.error() != QHostInfo::NoError || addresses.isEmpty()) {
            fail(QStringLiteral("MQTT 地址解析失败：%1").arg(info.errorString()));
            return;
        }
        const auto ipv4 = std::find_if(addresses.cbegin(), addresses.cend(), [](const QHostAddress &candidate) {
            return candidate.protocol() == QAbstractSocket::IPv4Protocol;
        });
        connectAddress((ipv4 == addresses.cend() ? addresses.first() : *ipv4).toString());
    });
}

void MqttDataSource::connectAddress(const QString &address)
{
    const QString host = address.contains(':') ? QStringLiteral("[%1]").arg(address) : address;
    const QByteArray uri = QStringLiteral("tcp://%1:%2").arg(host).arg(port_).toUtf8();
    const auto error = connection_->open(uri, timeoutMs_);
    if (!error.isEmpty()) {
        fail(error);
    }
}

void MqttDataSource::subscribe()
{
    const QPointer<MqttDataSource> alive(this);
    const auto generation = generation_;
    subscribing_ = true;
    phaseClock_.restart();
    emit connectionChanged(domain::ConnectionState::Subscribing,
        QStringLiteral("MQTT 已连接，正在确认 %1 类消息的订阅……").arg(connection_->topicCount()));
    if (!alive || !active_ || generation != generation_) {
        return;
    }
    const auto error = connection_->subscribe();
    if (!error.isEmpty()) {
        fail(error);
    }
}

void MqttDataSource::finishSubscriptions(const application::SubscriptionReplies &replies)
{
    // 最后一份回执与本次完整订阅表在同一批交付。没有任何可收主题时才按拒订重连。
    QStringList denied;
    for (auto it = replies.cbegin(); it != replies.cend(); ++it) {
        if (it->state == application::SubscriptionReply::State::Denied) {
            denied.append(it.key());
        }
    }
    denied.sort();
    const auto total = replies.size();
    const auto granted = total - denied.size();
    if (!granted) {
        fail(QStringLiteral("Broker 拒绝订阅全部 %1 类消息（SUBACK 0x80）。").arg(total));
        return;
    }
    const auto detail = denied.isEmpty()
        ? QStringLiteral("%1 类消息订阅就绪（QoS≤1）；收到报文后显示数据。").arg(total)
        : QStringLiteral("%1/%2 类消息订阅就绪，Broker 拒绝订阅 %3（SUBACK 0x80）。")
            .arg(granted).arg(total).arg(denied.join(QStringLiteral("、")));
    ready_ = true;
    nextRetryMs_ = initialRetryMs;
    emit connectionChanged(domain::ConnectionState::Connected, detail);
}

void MqttDataSource::drain()
{
    if (!active_ || !connection_) {
        return;
    }
    const QPointer<MqttDataSource> alive(this);
    const auto generation = generation_;
    auto batch = connection_->takeBatch();
    if (!batch.subscriptions.isEmpty()) {
        emit subscriptionsChanged(batch.subscriptions);
        if (!alive || !active_ || generation != generation_) {
            return;
        }
    }
    if (!batch.failure.isEmpty()) {
        fail(batch.failure);
        return;
    }
    if (!batch.diagnostic.isEmpty()) {
        emit diagnosticReceived(batch.diagnostic);
    }
    if (!alive || !active_ || generation != generation_) {
        return;
    }
    if (batch.connected && !subscribing_) {
        subscribe();
        return;
    }
    if (!ready_ && batch.subscriptionsSettled) {
        finishSubscriptions(batch.subscriptions);
        if (!alive || !active_ || generation != generation_) {
            return;
        }
    }
    if (ready_) {
        if (batch.receipt) {
            commandClock_.invalidate();
            emit uplinkFinished(batch.receipt->requestId, batch.receipt->error);
            if (!alive || !active_ || generation != generation_) {
                return;
            }
        } else if (commandClock_.isValid() && commandClock_.elapsed() >= timeoutMs_) {
            fail(QStringLiteral("MQTT 操作回执超时，执行结果未知。将重连，不重发。"));
            return;
        }
        deliverBatch(batch);
    } else if (phaseClock_.elapsed() >= timeoutMs_) {
        fail(subscribing_ ? QStringLiteral("MQTT 订阅确认超时，请检查 Broker 权限。")
                          : QStringLiteral("MQTT 连接超时，请检查地址、端口及 Broker。"));
    }
}

void MqttDataSource::deliverBatch(MqttBatch &batch)
{
    const QPointer<MqttDataSource> alive(this);
    const auto generation = generation_;
    for (const auto &packet : batch.inArrivalOrder()) {
        const auto &topic = mqtt::topics[packet.topicIndex];
        if (const auto *message = std::get_if<domain::BasicMessage>(&packet.payload)) {
            emit basicMessageReceived(*message, packet.ageMs());
        } else {
            const auto name = QString::fromLatin1(topic.name);
            const auto decoded = protocol::decode(name, std::get<QByteArray>(packet.payload));
            if (decoded.message) {
                emit basicMessageReceived(*decoded.message, packet.ageMs());
            } else {
                emit diagnosticReceived(QStringLiteral("已丢弃 %1 坏包：%2").arg(name, decoded.error));
            }
        }

        // 同步槽可能停止或切换会话。身份和比赛状态处理结束前不能解除发送阻挡。
        if (!alive || !active_ || generation != generation_) {
            return;
        }
        if (topic.affectsControl || topic.affectsCommand) {
            connection_->stateDelivered(packet.topicIndex);
        }
    }
}

std::shared_ptr<const application::HeavyControlWriteClock> MqttDataSource::controlWriteClock() const
{
    return controlWrites_;
}

QString MqttDataSource::submitUplink(const application::UplinkSubmission &request)
{
    Q_ASSERT(QThread::currentThread() == thread());
    const auto *spec = domain::operationSpec(request.action);
    if (!spec || spec->seat != seat_ || request.robotId != robotId_
        || !domain::isOperatorSeat(seat_, robotId_)) {
        return QStringLiteral("操作席位或身份与当前 MQTT 连接不符。");
    }
    if (!active_ || !ready_ || !connection_) {
        return QStringLiteral("当前 MQTT 连接尚未就绪。");
    }
    if (request.action == domain::Operation::CustomControl && !request.requestId
        && request.topic == QLatin1String(protocol::customControlContract.name)) {
        return connection_->submitControl(request.topic.toUtf8(), request.payload);
    }
    if (!request.requestId || !matchesCommand(request.action, request.topic)) {
        return QStringLiteral("操作与可用的 MQTT 上行主题不符。");
    }
    const auto error = connection_->submitCommand(request.requestId, request.topic.toUtf8(), request.payload);
    if (error.isEmpty()) {
        commandClock_.start();
    }
    return error;
}

void MqttDataSource::releaseAttempt()
{
    ready_ = false;
    subscribing_ = false;
    ++generation_;
    poll_.stop();
    if (lookupId_ >= 0) {
        QHostInfo::abortHostLookup(lookupId_);
        lookupId_ = -1;
    }
    // 先让代次和解析请求失效，再等本次连接的回调退出。
    connection_.reset();
    phaseClock_.invalidate();
    commandClock_.invalidate();
}

void MqttDataSource::fail(const QString &detail)
{
    releaseAttempt();
    const int delayMs = nextRetryMs_;
    nextRetryMs_ = qMin(maxRetryMs, delayMs * 2);
    // 先启动重试计时器，状态通知中同步停止时才能一并取消。
    retryTimer_.start(delayMs);
    emit connectionChanged(domain::ConnectionState::RetryWaiting,
        QStringLiteral("%1 %2 毫秒后自动重连，可点击“停止”取消。").arg(detail).arg(delayMs));
}

void MqttDataSource::stop()
{
    Q_ASSERT(QThread::currentThread() == thread());
    if (!active_) {
        return;
    }
    active_ = false;
    retryTimer_.stop();
    releaseAttempt();
    emit connectionChanged(domain::ConnectionState::Disconnected, QStringLiteral("MQTT 已停止，连接与接收数据已清理。"));
}

} // namespace rm27::transport
