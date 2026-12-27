#pragma once

#include "application/IDataSource.h"

#include <QElapsedTimer>
#include <QTimer>

namespace rm27::transport {

// 仅用于 preview 离线心跳。外部模拟器和官方设备都通过 MqttDataSource 接收。
class MockDataSource final : public application::IDataSource {
    Q_OBJECT

public:
    explicit MockDataSource(int intervalMs, QObject *parent = nullptr);

    void start() override;
    void stop() override;

private:
    void publishSnapshot();

    QTimer timer_;
    QElapsedTimer elapsed_;
    std::uint64_t sequence_ = 0;
};

} // namespace rm27::transport
