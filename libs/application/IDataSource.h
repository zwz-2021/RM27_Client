#pragma once

#include "SubscriptionReply.h"
#include "domain/ClientSnapshot.h"
#include "domain/BasicState.h"
#include "domain/ConnectionState.h"
#include "domain/OperationGrants.h"

#include <QByteArray>
#include <QMetaType>
#include <QObject>
#include <QString>
#include <memory>

Q_DECLARE_METATYPE(rm27::domain::ClientSnapshot)
Q_DECLARE_METATYPE(rm27::domain::ConnectionState)
Q_DECLARE_METATYPE(rm27::domain::BasicMessage)

namespace rm27::application {

class HeavyControlWriteClock;

// 会话通过授权检查后才生成。payload 是已编码的完整 MQTT 消息体，不包含传输头。
struct UplinkSubmission {
    int robotId;
    domain::Operation action;
    QString topic;
    QByteArray payload;
    quint64 requestId = 0; // 仅本地关联异步回执。连续控制使用 0，不写入协议。
};

// 所有信号和启停在对象所属线程处理，异步网络回调先进入连接专属队列。
// stop() 必须停止产生数据，start()/stop() 均允许重复调用。
// 异步适配器须取消或隔离旧会话回调，确保再次 start() 后不会混入旧快照。
class IDataSource : public QObject {
    Q_OBJECT

public:
    explicit IDataSource(QObject *parent = nullptr)
        : QObject(parent)
    {
    }
    ~IDataSource() override = default;

    virtual void start() = 0;
    virtual void stop() = 0;

signals:
    void connectionChanged(rm27::domain::ConnectionState state, const QString &detail);
    // 所属线程交付本次连接的订阅快照。回调内借用，跨回调保存时复制。
    void subscriptionsChanged(const rm27::application::SubscriptionReplies &replies);
    // 仅内置预览使用。模拟服务器与官方设备都通过 basicMessageReceived 交付实收报文。
    void snapshotReceived(const rm27::domain::ClientSnapshot &snapshot);
    // ageMs 从本机收包的单调时刻起算，包含等待 SUBACK 和事件循环的时间。
    // 引用只在回调期间有效，跨回调使用时保留值副本。
    void basicMessageReceived(const rm27::domain::BasicMessage &message, qint64 ageMs = 0);
    void diagnosticReceived(const QString &detail);
    // 只关联当前连接的离散请求。空错误表示收到 QoS 1 的 PUBACK，不能据此变更业务状态。
    void uplinkFinished(quint64 requestId, const QString &error);

private:
    friend class ClientSession;

    // 只由同线程的会话调用。预览等只读源不提供写出时钟，也不接受业务消息。
    virtual std::shared_ptr<const HeavyControlWriteClock> controlWriteClock() const
    {
        return {};
    }
    virtual QString submitUplink(const UplinkSubmission &)
    {
        return QStringLiteral("当前数据源不支持业务上行。");
    }
};

} // namespace rm27::application
