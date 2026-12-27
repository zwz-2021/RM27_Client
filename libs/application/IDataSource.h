#pragma once

#include "domain/ClientSnapshot.h"
#include "domain/BasicState.h"
#include "domain/ConnectionState.h"

#include <QMetaType>
#include <QObject>
#include <QString>

Q_DECLARE_METATYPE(rm27::domain::ClientSnapshot)
Q_DECLARE_METATYPE(rm27::domain::ConnectionState)
Q_DECLARE_METATYPE(rm27::domain::BasicMessage)

namespace rm27::application {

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
    // 仅内置预览使用。模拟服务器与官方设备都通过 basicMessageReceived 交付实收报文。
    void snapshotReceived(const rm27::domain::ClientSnapshot &snapshot);
    // ageMs 从本机收包的单调时刻起算，包含等待 SUBACK 和事件循环的时间。
    // 引用只在回调期间有效，跨回调使用时保留值副本。
    void basicMessageReceived(const rm27::domain::BasicMessage &message, qint64 ageMs = 0);
    void diagnosticReceived(const QString &detail);
};

} // namespace rm27::application
