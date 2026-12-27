#pragma once

#include "domain/OperationGrants.h"
#include "domain/RunMode.h"
#include <QByteArray>
#include <QString>
#include <optional>

namespace rm27::config {

struct WindowConfig {
    QString title = QStringLiteral("RM27 Client");
    int width = 1280;
    int height = 800;
};

struct SimulationConfig {
    int intervalMs = 1000;
};

struct LoggingConfig {
    // 空目录由应用层解析为系统提供的可写应用数据目录。
    QString directory;
};

struct MqttConfig {
    QString host = QStringLiteral("192.168.12.1");
    int port = 3333;
    int robotId = 1;
    int connectTimeoutMs = 5000;
};

struct VideoConfig {
    QString bindAddress = QStringLiteral("192.168.12.2");
    int port = 3334;
    // 保留原 C++ 配置字段。正式、模拟两种配置都从 video.enabled 读取这个值。
    bool simulationPreview = false;

    bool operatorVideoEnabled() const
    {
        return simulationPreview;
    }
};

struct AppConfig {
    domain::RunMode mode = domain::RunMode::Official;
    WindowConfig window;
    SimulationConfig simulation;
    LoggingConfig logging;
    MqttConfig mqtt;
    VideoConfig video;
    domain::OperatorSeat seat = domain::OperatorSeat::Unspecified;
    domain::OperationGrants permissions;
};

// 成功时 config 与 revision 对应同一次读取或保存，失败时 error 带文件路径。
struct ConfigResult {
    std::optional<AppConfig> config;
    QString error;
    QByteArray revision;
};

// 同步读取文件或 Qt 资源。仅解析配置，不启动连接或监控文件变化。
ConfigResult loadConfig(const QString &path);

// 过滤资源和模板。实际写入能力由保存时的文件锁与原子替换决定。
bool isEditableConfigPath(const QString &path);

// 仅在会话停止后调用。expectedRevision 必须来自上次成功结果，保存成功后用新版本替换。
ConfigResult saveInfantryConfig(const QString &path, int robotId, const QByteArray &expectedRevision);

} // namespace rm27::config
