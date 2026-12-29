#pragma once

#include "config/AppConfig.h"

#include <QObject>
#include <QStringList>
#include <QVariantMap>

namespace rm27::client {

// 返回本次接入的地址、端口、超时（毫秒）和图传开关副本，供选机表单和工作台只读核对。
QVariantMap connectionParameters(const config::AppConfig &settings);

// 仅在 GUI 线程使用。选机阶段只准备参数，不持有网络、输入或工作台对象。
class ConnectionPicker final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QStringList targets READ targets CONSTANT)
    Q_PROPERTY(QStringList targetSeats READ targetSeats CONSTANT)
    Q_PROPERTY(QVariantMap selection READ selection NOTIFY selectionChanged)

public:
    explicit ConnectionPicker(std::optional<config::ConfigResult> sample);

    QStringList targets() const;
    // 与 targets 同序的席位键，只用于选机图标和说明。
    QStringList targetSeats() const;
    QVariantMap selection() const { return selection_; }

    // 选择项从 0 开始，-1 表示未选。界面不接受独立的席位、编号或许可参数。
    Q_INVOKABLE void choose(bool simulation, bool blue, int index);
    Q_INVOKABLE void confirm();
    // 从 selection 取得一次性表单标识。同步返回空串表示已保存，否则显示原因并保留表单。
    Q_INVOKABLE QString saveSettings(const QString &token, const QVariantMap &form);
    Q_INVOKABLE QString resetSettings(const QString &token);
    // 只保留上次环境和阵营作为提示。再次选中对象时重新读取对应的本机设置。
    void clearTarget();

    // 连接请求发出时读取值副本。参数无效时没有配置，原因见 selection.error。
    config::ConfigResult profile() const { return profile_; }

signals:
    void selectionChanged();
    void connectionRequested();

private:
    void readTarget(domain::RunMode mode, int robotId);
    QString storeSettings(const config::AppConfig &settings);
    bool canEdit(const QString &token) const;

    const std::optional<config::ConfigResult> sample_;
    config::ConfigResult profile_;
    QVariantMap selection_;
    quint64 generation_ = 0;
    bool connected_ = false;
};

} // namespace rm27::client
