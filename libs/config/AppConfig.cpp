#include "AppConfig.h"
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
#include "domain/BasicData.h"

#include <algorithm>
#include <cmath>

namespace rm27::config {
namespace {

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

ConfigResult readConfig(const QString &source, QJsonObject &object)
{
    const auto failure = [&source](const QString &reason) -> ConfigResult {
        return {std::nullopt, QStringLiteral("%1\n%2").arg(source, reason)};
    };

    QFile file(source);
    if (!file.open(QIODevice::ReadOnly)) {
        return failure(QStringLiteral("无法读取配置：%1").arg(file.errorString()));
    }
    const QByteArray contents = file.readAll();
    if (file.error() != QFileDevice::NoError) {
        return failure(QStringLiteral("读取配置失败：%1").arg(file.errorString()));
    }

    QJsonParseError parseError;
    const QJsonDocument document = QJsonDocument::fromJson(contents, &parseError);
    if (parseError.error != QJsonParseError::NoError) {
        return failure(QStringLiteral("JSON 字节偏移 %1：%2")
                           .arg(parseError.offset).arg(parseError.errorString()));
    }
    if (!document.isObject()) {
        return failure(QStringLiteral("配置根节点必须是 JSON 对象。"));
    }

    object = document.object();
    QString error = checkKeys(object, {"mode", "seat", "window", "simulation", "logging", "mqtt", "video"});
    if (!error.isEmpty()) {
        return failure(error);
    }
    if (!object.value("mode").isString()) {
        return failure(QStringLiteral("字段 mode 必须是字符串：official、simulation 或 preview。"));
    }
    const auto mode = domain::parseRunMode(object.value("mode").toString().toStdString());
    if (!mode) {
        return failure(QStringLiteral("字段 mode 仅支持 official、simulation 或 preview；回放尚未实现。"));
    }
    AppConfig config;
    config.mode = *mode;
    if (*mode == domain::RunMode::Simulation) {
        config.mqtt.host = QStringLiteral("127.0.0.1");
        config.video.bindAddress = QStringLiteral("127.0.0.1");
    }

    if (object.contains("seat")) {
        const auto seat = object.value("seat").toString();
        if (seat == QStringLiteral("infantry")) {
            config.seat = domain::OperatorSeat::Infantry;
        } else if (seat == QStringLiteral("heavy")) {
            config.seat = domain::OperatorSeat::Heavy;
        } else if (seat == QStringLiteral("commander")) {
            config.seat = domain::OperatorSeat::Commander;
        } else if (seat != QStringLiteral("unspecified")) {
            return failure(QStringLiteral("字段 seat 仅支持字符串 infantry、heavy、commander 或 unspecified。"));
        }
    }

    QJsonObject video;
    error = readSection(object, QStringLiteral("video"), {"bindAddress", "port", "simulationPreview"}, video);
    if (!error.isEmpty()) return failure(error);
    if (video.contains("simulationPreview")) {
        const auto preview = video.value("simulationPreview");
        if (!preview.isBool()) return failure(QStringLiteral("字段 video.simulationPreview 必须是布尔值。"));
        if (*mode != domain::RunMode::Simulation || !domain::canPreviewSimulation(config.seat))
            return failure(QStringLiteral("video.simulationPreview 仅适用于重装席和指挥席的 simulation 配置。"));
        config.video.simulationPreview = preview.toBool();
    }
    if (video.contains("bindAddress")) {
        const QHostAddress address(video.value("bindAddress").toString());
        if (address.protocol() != QAbstractSocket::IPv4Protocol) {
            return failure(QStringLiteral("字段 video.bindAddress 必须是本机 IPv4 地址。"));
        }
        config.video.bindAddress = address.toString();
    }
    error = readInteger(video, "port", "video.port", 1, 65535, config.video.port);
    if (!error.isEmpty()) return failure(error);

    QJsonObject mqtt;
    error = readSection(object, QStringLiteral("mqtt"),
                        {"host", "port", "robotId", "connectTimeoutMs"}, mqtt);
    if (!error.isEmpty()) return failure(error);
    if (mqtt.contains("host")) {
        const auto host = mqtt.value("host");
        if (!host.isString() || host.toString().isEmpty() || host.toString().size() > 253
            || host.toString().contains(QRegularExpression(QStringLiteral("[\\s/\\\\]")))) {
            return failure(QStringLiteral("字段 mqtt.host 必须是无空白、无协议前缀的主机名或 IP。"));
        }
        config.mqtt.host = host.toString();
    }
    error = readInteger(mqtt, "port", "mqtt.port", 1, 65535, config.mqtt.port);
    if (!error.isEmpty()) return failure(error);
    error = readInteger(mqtt, "robotId", "mqtt.robotId", 1, 109, config.mqtt.robotId);
    if (!error.isEmpty()) return failure(error);
    error = checkReceiveId(config.mqtt.robotId);
    if (!error.isEmpty()) return failure(error);
    if (config.seat == domain::OperatorSeat::Heavy) {
        const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(config.mqtt.robotId));
        if (!identity || identity->role != domain::RobotRole::Heavy)
            return failure(QStringLiteral("重装席位的 mqtt.robotId 必须为红方 1 或蓝方 101。"));
    }
    // P-007 uses the aerial MQTT identity even if no aerial robot is fielded.
    if (config.seat == domain::OperatorSeat::Commander) {
        const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(config.mqtt.robotId));
        if (!identity || identity->role != domain::RobotRole::Aerial)
            return failure(QStringLiteral("指挥席位的 mqtt.robotId 必须为红方 6 或蓝方 106。"));
    }
    error = readInteger(mqtt, "connectTimeoutMs", "mqtt.connectTimeoutMs", 100, 60000,
                        config.mqtt.connectTimeoutMs);
    if (!error.isEmpty()) return failure(error);

    QJsonObject window;
    error = readSection(object, QStringLiteral("window"), {"title", "width", "height"}, window);
    if (!error.isEmpty()) {
        return failure(error);
    }
    if (window.contains("title")) {
        const auto title = window.value("title");
        if (!title.isString() || title.toString().trimmed().isEmpty()) {
            return failure(QStringLiteral("字段 window.title 必须是非空字符串。"));
        }
        config.window.title = title.toString().trimmed();
    }
    error = readInteger(window, QStringLiteral("width"), QStringLiteral("window.width"),
                        640, 7680, config.window.width);
    if (!error.isEmpty()) {
        return failure(error);
    }
    error = readInteger(window, QStringLiteral("height"), QStringLiteral("window.height"),
                        480, 4320, config.window.height);
    if (!error.isEmpty()) {
        return failure(error);
    }

    QJsonObject simulation;
    error = readSection(object, QStringLiteral("simulation"), {"intervalMs"}, simulation);
    if (!error.isEmpty()) {
        return failure(error);
    }
    error = readInteger(simulation, QStringLiteral("intervalMs"),
                        QStringLiteral("simulation.intervalMs"), 100, 60000,
                        config.simulation.intervalMs);
    if (!error.isEmpty()) {
        return failure(error);
    }

    QJsonObject logging;
    error = readSection(object, QStringLiteral("logging"), {"directory"}, logging);
    if (!error.isEmpty()) {
        return failure(error);
    }
    if (logging.contains("directory")) {
        if (!logging.value("directory").isString()) {
            return failure(QStringLiteral("字段 logging.directory 必须是字符串。"));
        }
        config.logging.directory = logging.value("directory").toString();
    }

    return {config, {}, QCryptographicHash::hash(contents, QCryptographicHash::Sha256)};
}

bool isTemplate(const QString &fileName)
{
    return fileName.compare(QStringLiteral("defaults.json"), Qt::CaseInsensitive) == 0
        || fileName.endsWith(QStringLiteral(".example.json"), Qt::CaseInsensitive);
}

QString editableTarget(const QString &path)
{
    if (path.isEmpty() || path.startsWith(":/")) return {};
    const QFileInfo file(path);
    if (!file.isFile() || isTemplate(file.fileName())) return {};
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
    const auto failure = [&path](const QString &reason) -> ConfigResult {
        return {std::nullopt, QStringLiteral("%1\n%2").arg(path, reason), {}};
    };
    const QString target = editableTarget(path);
    if (target.isEmpty()) {
        return failure(QStringLiteral("请用个人配置启动。可将示例复制到 configs/local.json 后用 -ConfigFile 打开。"));
    }
    const QString error = checkReceiveId(robotId);
    if (!error.isEmpty()) return failure(error);

    // Serialize saves from different clients, then compare with the revision that the user opened.
    QLockFile lock(target + QStringLiteral(".lock"));
    if (!lock.tryLock(0)) {
        return failure(lock.error() == QLockFile::LockFailedError
            ? QStringLiteral("其他客户端正在保存此配置，请稍后重试。")
            : QStringLiteral("无法在个人配置目录建立写锁，请检查目录写入权限。"));
    }
    QJsonObject object;
    auto result = readConfig(target, object);
    if (!result.config) return result;
    if (result.revision != expectedRevision) {
        return failure(QStringLiteral("个人配置已被修改，请重开客户端载入最新配置。"));
    }
    if (result.config->mode == domain::RunMode::Preview) {
        return failure(QStringLiteral("预览模式没有 MQTT 接收身份。"));
    }
    if (result.config->seat == domain::OperatorSeat::Heavy) {
        return failure(QStringLiteral("不能用步兵接收设置覆盖重装席位配置。"));
    }
    if (result.config->seat == domain::OperatorSeat::Commander) {
        return failure(QStringLiteral("不能用步兵接收设置覆盖指挥席位配置。"));
    }
    object.insert(QStringLiteral("seat"), QStringLiteral("infantry"));
    auto mqtt = object.value(QStringLiteral("mqtt")).toObject();
    mqtt.insert(QStringLiteral("robotId"), robotId);
    object.insert(QStringLiteral("mqtt"), mqtt);
    const auto contents = QJsonDocument(object).toJson();
    QSaveFile file(target);
    file.setDirectWriteFallback(false);
    if (!file.open(QIODevice::WriteOnly) || file.write(contents) != contents.size() || !file.commit()) {
        return failure(QStringLiteral("无法保存个人配置：%1").arg(file.errorString()));
    }
    result.config->seat = domain::OperatorSeat::Infantry;
    result.config->mqtt.robotId = robotId;
    result.revision = QCryptographicHash::hash(contents, QCryptographicHash::Sha256);
    return result;
}

} // namespace rm27::config
