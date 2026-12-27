#pragma once

#include "application/IDataSource.h"

namespace rm27::transport {

// 配置读取失败时保持会话接口可用，窗口只展示错误，不建立连接。
class UnavailableDataSource final : public application::IDataSource {
    Q_OBJECT

public:
    explicit UnavailableDataSource(QObject *parent = nullptr);

    void start() override;
    void stop() override;
};

} // namespace rm27::transport
