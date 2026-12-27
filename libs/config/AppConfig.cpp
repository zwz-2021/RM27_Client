#include "AppConfig.h"
#include "domain/BasicData.h"
#include "domain/VideoAccess.h"

#include <QCryptographicHash>
#include <QFile>
#include <QFileInfo>
#include <QHostAddress>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonParseError>
#include <QLockFile>
#include <QRegularExpression>
#include <QSaveFile>
#include <QStringList>

#include <algorithm>
#include <cmath>

namespace rm27::config {
namespace {

constexpr int MaxPort = 65535;
constexpr int MaxHostCharacters = 253;
constexpr int MinConnectTimeoutMs = 100;
constexpr int MaxConnectTimeoutMs = 60000;
constexpr int MinHeartbeatIntervalMs = 100;
constexpr int MaxHeartbeatIntervalMs = 60000;

QString checkKeys(const QJsonObject &object, const QStringList &allowed,
                  const QString &prefix = {})
{
    for (auto it = object.constBegin(); it != object.constEnd(); ++it) {
        if (!allowed.contains(it.key())) {
            return QStringLiteral("未知配置字段：%1%2").arg(prefix, it.key());
        }
    }
    return {};
}

QString readSection(const QJsonObject &root, const QString &name,
                    const QStringList &allowed, QJsonObject &section)
{
    if (!root.contains(name)) {
        return {};
    }
    if (!root.value(name).isObject()) {
        return QStringLiteral("字段 %1 必须是 JSON 对象。").arg(name);
    }
    section = root.value(name).toObject();
    return checkKeys(section, allowed, name + '.');
}

QString readInteger(const QJsonObject &object, const QString &key, const QString &path,
                    int minimum, int maximum, int &destination)
{
    if (!object.contains(key)) {
        return {};
    }
    const QJsonValue value = object.value(key);
    const double number = value.toDouble();
    if (!value.isDouble() || !std::isfinite(number) || std::floor(number) != number
        || number < minimum || number > maximum) {
        return QStringLiteral("字段 %1 必须是 %2 到 %3 之间的整数。")
            .arg(path).arg(minimum).arg(maximum);
    }
    destination = static_cast<int>(number);
    return {};
}

QString checkReceiveId(int robotId)
{
    if (std::find(domain::mqttRobotIds.begin(), domain::mqttRobotIds.end(), robotId)
        == domain::mqttRobotIds.end()) {
        return QStringLiteral("mqtt.robotId 须为机器人 1、3–9 或蓝方对应 +100；本地选择不代表官方授权。");
    }
    return {};
}

QString readProfile(const QJsonObject &object, AppConfig &config)
{
    const auto error = checkKeys(object, {"mode", "seat", "window", "simulation", "logging", "mqtt", "video"});
    if (!error.isEmpty()) {
        return error;
    }
    if (!object.value("mode").isString()) {
        return QStringLiteral("字段 mode 必须是字符串：official、simulation 或 preview。");
    }
    const auto mode = domain::parseRunMode(object.value("mode").toString().toStdString());
    if (!mode) {
        return QStringLiteral("字段 mode 仅支持 official、simulation 或 preview；回放尚未实现。");
    }
    config.mode = *mode;
    // 模式只提供默认地址，后续各节允许显式覆盖。
    if (config.mode == domain::RunMode::Simulation) {
        config.mqtt.host = QStringLiteral("127.0.0.1");
        config.video.bindAddress = QStringLiteral("127.0.0.1");
    }

    if (!object.contains("seat")) {
        return {};
    }
    const QString seat = object.value("seat").toString();
    if (seat == QStringLiteral("infantry")) {
        config.seat = domain::OperatorSeat::Infantry;
    } else if (seat == QStringLiteral("heavy")) {
        config.seat = domain::OperatorSeat::Heavy;
    } else if (seat == QStringLiteral("commander")) {
        config.seat = domain::OperatorSeat::Commander;
    } else if (seat != QStringLiteral("unspecified")) {
        return QStringLiteral("字段 seat 仅支持字符串 infantry、heavy、commander 或 unspecified。");
    }
    return {};
}

QString readVideo(const QJsonObject &object, AppConfig &config)
{
    QJsonObject video;
    const auto error = readSection(object, "video", {"bindAddress", "port", "simulationPreview"}, video);
    if (!error.isEmpty()) {
        return error;
    }
    if (video.contains("simulationPreview")) {
        const auto preview = video.value("simulationPreview");
        if (!preview.isBool()) {
            return QStringLiteral("字段 video.simulationPreview 必须是布尔值。");
        }
        if (config.mode != domain::RunMode::Simulation || !domain::canPreviewSimulation(config.seat)) {
            return QStringLiteral("video.simulationPreview 仅适用于重装席和指挥席的 simulation 配置。");
        }
        config.video.simulationPreview = preview.toBool();
    }
    if (video.contains("bindAddress")) {
        const QHostAddress address(video.value("bindAddress").toString());
        if (address.protocol() != QAbstractSocket::IPv4Protocol) {
            return QStringLiteral("字段 video.bindAddress 必须是本机 IPv4 地址。");
        }
        config.video.bindAddress = address.toString();
    }
    return readInteger(video, "port", "video.port", 1, MaxPort, config.video.port);
}

QString checkSeatIdentity(domain::OperatorSeat seat, int robotId)
{
    const auto error = checkReceiveId(robotId);
    if (!error.isEmpty()) {
        return error;
    }
    const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(robotId));
    if (seat == domain::OperatorSeat::Heavy && (!identity || identity->role != domain::RobotRole::Heavy)) {
        return QStringLiteral("重装席位的 mqtt.robotId 必须为红方 1 或蓝方 101。");
    }
    // P-007 指挥席始终沿用空中机器人身份，与空中系统是否上场无关。
    if (seat == domain::OperatorSeat::Commander && (!identity || identity->role != domain::RobotRole::Aerial)) {
        return QStringLiteral("指挥席位的 mqtt.robotId 必须为红方 6 或蓝方 106。");
    }
    return {};
}

QString readMqtt(const QJsonObject &object, AppConfig &config)
{
    QJsonObject mqtt;
    auto error = readSection(object, "mqtt", {"host", "port", "robotId", "connectTimeoutMs"}, mqtt);
    if (!error.isEmpty()) {
        return error;
    }
    if (mqtt.contains("host")) {
        const QString host = mqtt.value("host").toString();
        if (host.isEmpty() || host.size() > MaxHostCharacters
            || host.contains(QRegularExpression(QStringLiteral("[\\s/\\\\]")))) {
            return QStringLiteral("字段 mqtt.host 必须是无空白、无协议前缀的主机名或 IP。");
        }
        config.mqtt.host = host;
    }
    error = readInteger(mqtt, "port", "mqtt.port", 1, MaxPort, config.mqtt.port);
    if (!error.isEmpty()) {
        return error;
    }
    error = readInteger(mqtt, "robotId", "mqtt.robotId", domain::mqttRobotIds.front(),
                        domain::mqttRobotIds.back(), config.mqtt.robotId);
    if (!error.isEmpty()) {
        return error;
    }
    error = checkSeatIdentity(config.seat, config.mqtt.robotId);
    if (!error.isEmpty()) {
        return error;
    }
    return readInteger(mqtt, "connectTimeoutMs", "mqtt.connectTimeoutMs",
                       MinConnectTimeoutMs, MaxConnectTimeoutMs, config.mqtt.connectTimeoutMs);
}

QString readWindow(const QJsonObject &object, AppConfig &config)
{
    QJsonObject window;
    auto error = readSection(object, "window", {"title", "width", "height"}, window);
    if (!error.isEmpty()) {
        return error;
    }
    if (window.contains("title")) {
        const QString title = window.value("title").toString().trimmed();
        if (title.isEmpty()) {
            return QStringLiteral("字段 window.title 必须是非空字符串。");
        }
        config.window.title = title;
    }
    error = readInteger(window, "width", "window.width", 640, 7680, config.window.width);
    if (!error.isEmpty()) {
        return error;
    }
    return readInteger(window, "height", "window.height", 480, 4320, config.window.height);
}

QString readSimulation(const QJsonObject &object, AppConfig &config)
{
    QJsonObject simulation;
    const auto error = readSection(object, "simulation", {"intervalMs"}, simulation);
    if (!error.isEmpty()) {
        return error;
    }
    return readInteger(simulation, "intervalMs", "simulation.intervalMs",
                       MinHeartbeatIntervalMs, MaxHeartbeatIntervalMs, config.simulation.intervalMs);
}

QString readLogging(const QJsonObject &object, AppConfig &config)
{
    QJsonObject logging;
    const auto error = readSection(object, "logging", {"directory"}, logging);
    if (!error.isEmpty()) {
        return error;
    }
    if (logging.contains("directory")) {
        const auto directory = logging.value("directory");
        if (!directory.isString()) {
            return QStringLiteral("字段 logging.directory 必须是字符串。");
        }
        config.logging.directory = directory.toString();
    }
    return {};
}

ConfigResult configError(const QString &source, const QString &reason)
{
    return {std::nullopt, QStringLiteral("%1\n%2").arg(source, reason), {}};
}

QByteArray configRevision(const QByteArray &contents)
{
    // 比较完整文件，连其他客户端修改的无关字段也不能覆盖。
    return QCryptographicHash::hash(contents, QCryptographicHash::Sha256);
}

ConfigResult readConfig(const QString &source, QJsonObject &object)
{
    QFile file(source);
    if (!file.open(QIODevice::ReadOnly)) {
        return configError(source, QStringLiteral("无法读取配置：%1").arg(file.errorString()));
    }
    const QByteArray contents = file.readAll();
    if (file.error() != QFileDevice::NoError) {
        return configError(source, QStringLiteral("读取配置失败：%1").arg(file.errorString()));
    }

    QJsonParseError parseError;
    const QJsonDocument document = QJsonDocument::fromJson(contents, &parseError);
    if (parseError.error != QJsonParseError::NoError) {
        return configError(source, QStringLiteral("JSON 字节偏移 %1：%2")
                           .arg(parseError.offset).arg(parseError.errorString()));
    }
    if (!document.isObject()) {
        return configError(source, QStringLiteral("配置根节点必须是 JSON 对象。"));
    }

    object = document.object();
    // 先确定席位和默认端点。保持校验顺序，错误只报告第一个无效字段。
    AppConfig config;
    for (const auto parse : {readProfile, readVideo, readMqtt, readWindow, readSimulation, readLogging}) {
        const auto error = parse(object, config);
        if (!error.isEmpty()) {
            return configError(source, error);
        }
    }
    return {config, {}, configRevision(contents)};
}

bool isTemplate(const QString &fileName)
{
    return fileName.compare(QStringLiteral("defaults.json"), Qt::CaseInsensitive) == 0
        || fileName.endsWith(QStringLiteral(".example.json"), Qt::CaseInsensitive);
}

QString editableTarget(const QString &path)
{
    if (path.isEmpty() || path.startsWith(":/")) {
        return {};
    }
    const QFileInfo file(path);
    if (!file.isFile() || isTemplate(file.fileName())) {
        return {};
    }
    // 经符号链接打开的模板也必须只读。
    const QString target = file.canonicalFilePath();
    return isTemplate(QFileInfo(target).fileName()) ? QString{} : target;
}

} // namespace

ConfigResult loadConfig(const QString &path)
{
    QJsonObject object;
    return readConfig(path.startsWith(":/") ? path : QFileInfo(path).absoluteFilePath(), object);
}

bool isEditableConfigPath(const QString &path)
{
    return !editableTarget(path).isEmpty();
}

ConfigResult saveInfantryConfig(const QString &path, int robotId, const QByteArray &expectedRevision)
{
    const QString target = editableTarget(path);
    if (target.isEmpty()) {
        return configError(path, QStringLiteral("请用个人配置启动。可将示例复制到 configs/local.json 后用 -ConfigFile 打开。"));
    }
    const QString error = checkReceiveId(robotId);
    if (!error.isEmpty()) {
        return configError(path, error);
    }

    // 拿到写锁后再读当前文件，避免两个客户端用同一版本先后覆盖对方。
    QLockFile lock(target + QStringLiteral(".lock"));
    if (!lock.tryLock(0)) {
        return configError(path, lock.error() == QLockFile::LockFailedError
            ? QStringLiteral("其他客户端正在保存此配置，请稍后重试。")
            : QStringLiteral("无法在个人配置目录建立写锁，请检查目录写入权限。"));
    }
    QJsonObject object;
    auto result = readConfig(target, object);
    if (!result.config) {
        return result;
    }
    if (result.revision != expectedRevision) {
        return configError(path, QStringLiteral("个人配置已被修改，请重开客户端载入最新配置。"));
    }
    if (result.config->mode == domain::RunMode::Preview) {
        return configError(path, QStringLiteral("预览模式没有 MQTT 接收身份。"));
    }
    if (result.config->seat == domain::OperatorSeat::Heavy) {
        return configError(path, QStringLiteral("不能用步兵接收设置覆盖重装席位配置。"));
    }
    if (result.config->seat == domain::OperatorSeat::Commander) {
        return configError(path, QStringLiteral("不能用步兵接收设置覆盖指挥席位配置。"));
    }

    object.insert(QStringLiteral("seat"), QStringLiteral("infantry"));
    auto mqtt = object.value(QStringLiteral("mqtt")).toObject();
    mqtt.insert(QStringLiteral("robotId"), robotId);
    object.insert(QStringLiteral("mqtt"), mqtt);
    const auto contents = QJsonDocument(object).toJson();
    QSaveFile file(target);
    file.setDirectWriteFallback(false);
    if (!file.open(QIODevice::WriteOnly) || file.write(contents) != contents.size() || !file.commit()) {
        return configError(path, QStringLiteral("无法保存个人配置：%1").arg(file.errorString()));
    }
    result.config->seat = domain::OperatorSeat::Infantry;
    result.config->mqtt.robotId = robotId;
    result.revision = configRevision(contents);
    return result;
}

} // namespace rm27::config
