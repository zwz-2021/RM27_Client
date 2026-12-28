#pragma once

#include "config/AppConfig.h"

#include <QObject>
#include <QStringList>
#include <QVariantMap>

namespace rm27::client {

// 仅在 GUI 线程使用。选机阶段只准备参数，不持有网络、输入或工作台对象。
class ConnectionPicker final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QStringList targets READ targets CONSTANT)
    Q_PROPERTY(QVariantMap selection READ selection NOTIFY selectionChanged)

public:
    explicit ConnectionPicker(std::optional<config::ConfigResult> sample);

    QStringList targets() const;
    QVariantMap selection() const { return selection_; }

    // 选择项从 0 开始，-1 表示未选。界面不接受独立的席位、编号或许可参数。
    Q_INVOKABLE void choose(bool simulation, bool blue, int index);
    Q_INVOKABLE void confirm();

    // 连接请求发出时读取值副本。参数无效时没有配置，原因见 selection.error。
    std::optional<config::AppConfig> settings() const { return settings_; }

signals:
    void selectionChanged();
    void connectionRequested();

private:
    const std::optional<config::ConfigResult> sample_;
    std::optional<config::AppConfig> settings_;
    QVariantMap selection_;
};

} // namespace rm27::client
