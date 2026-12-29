#include "AppConfig.h"
#include "ConfigFile.h"
#include "domain/ConnectionKeys.h"
#include "domain/ConnectionTarget.h"
#include "domain/OperatorSeat.h"
#include "domain/RobotIdentity.h"
#include "domain/VideoAccess.h"

#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QHostAddress>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonParseError>
#include <QLockFile>
#include <QRegularExpression>
#include <QSaveFile>
#include <QStringList>
#include <QUrl>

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
    if (!domain::isMqttRobotId(robotId)) {
        return QStringLiteral("mqtt.robotId 须为机器人 1、3–9 或蓝方对应 +100；本地选择不代表官方授权。");
    }
    return {};
}

void setNetworkDefaults(domain::RunMode mode, AppConfig &config)
{
    config.mode = mode;
    if (mode == domain::RunMode::Simulation) {
        config.mqtt.host = QStringLiteral("127.0.0.1");
        config.video.bindAddress = QStringLiteral("127.0.0.1");
    }
}

QString readProfile(const QJsonObject &object, AppConfig &config)
{
    const auto error = checkKeys(object, {"mode", "seat", "window", "simulation", "logging", "mqtt", "video", "permissions"});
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
    // 模式只提供默认地址，后续各节允许显式覆盖。
    setNetworkDefaults(*mode, config);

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

// Qt 也能解释缩写和进制前缀。配置中的 IPv4 只用四段十进制，避免连到意外地址。
bool isIpv4Literal(const QString &text, const QHostAddress &address)
{
    return address.protocol() == QAbstractSocket::IPv4Protocol && address.toString() == text;
}

bool validBrokerHost(const QString &host)
{
    static const QRegularExpression invalidCharacters(QStringLiteral(R"([\s/\\@?#\x00-\x1f])"));
    if (host.isEmpty() || host.size() > MaxHostCharacters || host.contains(invalidCharacters)) {
        return false;
    }

    const QHostAddress address(host);
    if (!address.isNull()) {
        if (address.isMulticast() || address == QHostAddress::AnyIPv4 || address == QHostAddress::AnyIPv6
            || address == QHostAddress::Broadcast) {
            return false;
        }
        // MQTT 适配器在构造连接 URI 时为 IPv6 补方括号。
        return address.protocol() == QAbstractSocket::IPv6Protocol || isIpv4Literal(host, address);
    }

    // 只校验名称格式，解析留给传输层的异步 DNS。数字点串不能作为备用域名。
    static const QRegularExpression numeric(QStringLiteral(R"(^[0-9.]+$)"));
    if (host.contains(':') || host.contains(numeric)) {
        return false;
    }
    const QByteArray name = QUrl::toAce(host);
    return !name.isEmpty() && name.size() <= MaxHostCharacters;
}

QString readVideoSwitch(const QJsonObject &video, AppConfig &config)
{
    const auto key = QStringLiteral("enabled");
    const auto legacyKey = QStringLiteral("simulationPreview");
    if (!video.contains(key) && !video.contains(legacyKey)) {
        return {};
    }
    if (config.mode == domain::RunMode::Preview || !domain::hasOptionalVideo(config.seat)) {
        return QStringLiteral("视频接收开关仅适用于重装席和指挥席的网络配置。");
    }
    // 旧版文件改连接地址即可使用。并写两个开关时，拒绝有歧义或类型错误的值。
    if (video.contains(key) && video.contains(legacyKey) && video.value(key) != video.value(legacyKey)) {
        return QStringLiteral("video.enabled 与 video.simulationPreview 不一致，请只保留 video.enabled。");
    }
    const auto chosenKey = video.contains(key) ? key : legacyKey;
    const auto enabled = video.value(chosenKey);
    if (!enabled.isBool()) {
        return QStringLiteral("字段 video.%1 必须是布尔值。").arg(chosenKey);
    }
    config.video.simulationPreview = enabled.toBool();
    return {};
}

QString readVideo(const QJsonObject &object, AppConfig &config)
{
    QJsonObject video;
    auto error = readSection(object, "video", {"bindAddress", "port", "enabled", "simulationPreview"}, video);
    if (!error.isEmpty()) {
        return error;
    }
    error = readVideoSwitch(video, config);
    if (!error.isEmpty()) {
        return error;
    }
    if (video.contains("bindAddress")) {
        const auto text = video.value("bindAddress").toString();
        const QHostAddress address(text);
        if (!isIpv4Literal(text, address) || address.isMulticast() || address == QHostAddress::Broadcast) {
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
    // 步兵只读接收编号沿用已有范围。编号不会提升席位，专属数据另按席位匹配。
    if (seat == domain::OperatorSeat::Heavy && !domain::seatIdentityMatches(seat, robotId)) {
        return QStringLiteral("重装席位的 mqtt.robotId 必须为红方 1 或蓝方 101。");
    }
    if (seat == domain::OperatorSeat::Commander && !domain::seatIdentityMatches(seat, robotId)) {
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
        if (!validBrokerHost(host)) {
            return QStringLiteral("字段 mqtt.host 只填写主机名或 IP，请把端口单独填入 mqtt.port。");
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

QString readPermissions(const QJsonObject &root, AppConfig &config)
{
    if (!root.contains("permissions")) {
        return {}; // 兼容既有文件，默认没有任何发送许可。
    }
    QJsonObject section;
    const auto error = readSection(root, "permissions", {"mode", "robotId", "actions"}, section);
    if (!error.isEmpty()) {
        return error;
    }
    const auto robotId = config.mqtt.robotId;
    if (config.mode == domain::RunMode::Preview || !domain::isOperatorSeat(config.seat, robotId)) {
        return QStringLiteral("只有重装和指挥席的网络配置可填写 permissions。步兵只读。");
    }
    // 复制旧配置更换编号时，不能把前一个机器人的清单带给新身份。
    if (!root.value("mqtt").toObject().contains("robotId") || section.value("robotId").toInt(-1) != robotId) {
        return QStringLiteral("permissions.robotId 必须显式填写且与 mqtt.robotId 一致。");
    }
    if (section.contains("mode") && section.value("mode").toString() != QLatin1String(domain::modeKey(config.mode))) {
        return QStringLiteral("permissions.mode 与当前环境不一致，请重新核对授权。");
    }
    const auto actions = section.value("actions");
    if (!actions.isArray()) {
        return QStringLiteral("permissions.actions 必须是操作名数组。");
    }
    QStringList keys;
    for (const auto &item : actions.toArray()) {
        keys.append(item.toString());
    }
    return setPermissionActions(config, keys);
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

ConfigResult validateConfig(const QString &source, const QJsonObject &object)
{
    // 先确定席位和默认端点。保持校验顺序，错误只报告第一个无效字段。
    AppConfig config;
    for (const auto parse : {readProfile, readVideo, readMqtt, readPermissions,
                             readWindow, readSimulation, readLogging}) {
        const auto error = parse(object, config);
        if (!error.isEmpty()) {
            return configError(source, error);
        }
    }
    return {config, {}, {}};
}

} // namespace

ConfigResult detail::readConfig(const QString &source, QJsonObject &object)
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
    ConfigResult result;
    if (parseError.error != QJsonParseError::NoError) {
        result = configError(source, QStringLiteral("JSON 字节偏移 %1：%2")
                             .arg(parseError.offset).arg(parseError.errorString()));
    } else if (!document.isObject()) {
        result = configError(source, QStringLiteral("配置根节点必须是 JSON 对象。"));
    } else {
        object = document.object();
        result = validateConfig(source, object);
    }
    // 即使解析失败也保留已读文件的版本，修复时不覆盖他人刚保存的副本。
    result.revision = configRevision(contents);
    return result;
}

QString detail::readRevision(const QString &path, QByteArray &revision)
{
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) {
        return QStringLiteral("无法核对原配置：%1").arg(file.errorString());
    }
    const auto contents = file.readAll();
    if (file.error() != QFileDevice::NoError) {
        return QStringLiteral("读取原配置失败：%1").arg(file.errorString());
    }
    revision = configRevision(contents);
    return {};
}

ConfigResult detail::saveConfig(const QString &path, const QJsonObject &object, const QByteArray &expectedRevision)
{
    auto result = validateConfig(path, object);
    if (!result.config) {
        return result;
    }
    if (!QDir().mkpath(QFileInfo(path).absolutePath())) {
        return configError(path, QStringLiteral("无法创建本机设置目录，请检查写入权限。"));
    }
    QLockFile lock(path + QStringLiteral(".lock"));
    if (!lock.tryLock(0)) {
        return configError(path, lock.error() == QLockFile::LockFailedError
            ? QStringLiteral("其他客户端正在保存此配置，请稍后重试。")
            : QStringLiteral("无法在个人配置目录建立写锁，请检查目录写入权限。"));
    }
    // 空版本仅允许首次创建。拿到写锁后再核对全部内容，防止旧表单覆盖新设置。
    QByteArray currentRevision;
    if (QFileInfo::exists(path)) {
        if (const auto error = readRevision(path, currentRevision); !error.isEmpty()) {
            return configError(path, error);
        }
    }
    if (currentRevision != expectedRevision) {
        return configError(path, QStringLiteral("个人配置已被修改，请重开设置载入最新配置。"));
    }
    const auto contents = QJsonDocument(object).toJson();
    QSaveFile file(path);
    file.setDirectWriteFallback(false);
    if (!file.open(QIODevice::WriteOnly) || file.write(contents) != contents.size() || !file.commit()) {
        return configError(path, QStringLiteral("无法保存个人配置：%1").arg(file.errorString()));
    }
    result.revision = configRevision(contents);
    return result;
}

namespace {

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
    return detail::readConfig(path.startsWith(":/") ? path : QFileInfo(path).absoluteFilePath(), object);
}

QString setPermissionActions(AppConfig &settings, const QStringList &actions)
{
    domain::OperationGrants permissions;
    const auto robotId = settings.mqtt.robotId;
    for (const auto &key : actions) {
        const auto *spec = domain::operationForKey(key.toStdString());
        if (!spec) {
            return QStringLiteral("permissions.actions 出现无效操作名：%1。").arg(key);
        }
        if (permissions.allows(spec->action, settings.seat, robotId)) {
            return QStringLiteral("permissions.actions 重复列出 %1。").arg(key);
        }
        if (settings.mode == domain::RunMode::Preview || !permissions.record(spec->action, settings.seat, robotId)) {
            return QStringLiteral("当前席位不支持 permissions.actions 中的 %1。").arg(key);
        }
    }
    settings.permissions = permissions;
    return {};
}

AppConfig networkDefaults(domain::RunMode mode)
{
    AppConfig config;
    setNetworkDefaults(mode, config);
    config.mqtt.robotId = 0;
    return config;
}

ConfigResult connectionConfig(domain::RunMode mode, int robotId)
{
    const auto *target = domain::connectionTargetFor(robotId);
    if (!target || (mode != domain::RunMode::Official && mode != domain::RunMode::Simulation)) {
        return configError(QStringLiteral("选机"), QStringLiteral("请重新选择环境和连接对象。"));
    }
    auto config = networkDefaults(mode);
    config.seat = target->seat;
    config.mqtt.robotId = robotId;
    // 沿用正式样例，重装和指挥默认启用主图传。步兵始终接收。
    config.video.simulationPreview = domain::hasOptionalVideo(config.seat);
    return {config, {}, {}};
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

    QJsonObject object;
    const auto result = detail::readConfig(target, object);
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
    return detail::saveConfig(target, object, expectedRevision);
}

} // namespace rm27::config
