#include "UnavailableDataSource.h"

namespace rm27::transport {

UnavailableDataSource::UnavailableDataSource(QObject *parent)
    : IDataSource(parent)
{
}

void UnavailableDataSource::start()
{
    emit connectionChanged(domain::ConnectionState::Unavailable,
                           QStringLiteral("启动配置不可用，当前不会连接设备或发送指令。"));
}

void UnavailableDataSource::stop()
{
    emit connectionChanged(domain::ConnectionState::Disconnected,
                           QStringLiteral("数据源未连接。"));
}

} // namespace rm27::transport
