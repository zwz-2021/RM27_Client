#pragma once

#include "domain/OperationGrants.h"
#include "domain/RunMode.h"
#include <QByteArray>
#include <QString>
#include <QStringList>
#include <functional>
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

// 成功时 config 与 revision 对应同一次读取或保存。出错时 error 说明原因。
// 默认值没有版本。文件损坏时可用已读字节的 revision 确认恢复，读取失败则不可替换。
struct ConfigResult {
    std::optional<AppConfig> config;
    QString error;
    QByteArray revision;
};

// 同步读取文件或 Qt 资源。仅解析配置，不启动连接或监控文件变化。
ConfigResult loadConfig(const QString &path);

// 选机前预览环境默认端点。返回值未选席位和编号，不可用于启动会话。
AppConfig networkDefaults(domain::RunMode mode);

// 仅接受选机表中的网络身份。按环境取默认端点，不登记任何操作许可。
ConfigResult connectionConfig(domain::RunMode mode, int robotId);

// 本机设置按环境和编号隔离。未保存时返回选机默认值，坏文件或身份不符时拒绝连接。
ConfigResult loadConnectionProfile(domain::RunMode mode, int robotId);

// 只用于已登记许可的文件。返回的函数持有路径和版本副本，调用时同步核对，不解析或更新参数。
// 文件缺失、不可读或内容改变均返回 false。空版本不能作为许可凭据。
std::function<bool()> connectionProfileCheck(domain::RunMode mode, int robotId, const QByteArray &revision);

// 仅在选机页同步保存。席位须和编号一致，端口与超时（毫秒）复用 JSON 读入校验。
// expectedRevision 来自本次选机，成功后使用返回的新版本。失败时旧文件不变。
ConfigResult saveConnectionProfile(const AppConfig &settings, const QByteArray &expectedRevision);

// 按当前席位和编号校验整份操作名。空清单撤销全部登记，失败时保留原值并返回原因。
QString setPermissionActions(AppConfig &settings, const QStringList &actions);

// 过滤资源和模板。实际写入能力由保存时的文件锁与原子替换决定。
bool isEditableConfigPath(const QString &path);

// 仅在会话停止后调用。expectedRevision 必须来自上次成功结果，保存成功后用新版本替换。
ConfigResult saveInfantryConfig(const QString &path, int robotId, const QByteArray &expectedRevision);

} // namespace rm27::config
