#include "AppConfig.h"
#include "ConfigFile.h"

#include "domain/ConnectionKeys.h"
#include "domain/ConnectionTarget.h"
#include "domain/VideoAccess.h"

#include <QDir>
#include <QFileInfo>
#include <QStandardPaths>

namespace rm27::config {
namespace {

QString profilePath(domain::RunMode mode, int robotId)
{
    const auto directory = QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
    if (directory.isEmpty()) {
        return {};
    }
    return QDir(directory).filePath(QStringLiteral("connections/%1/%2.json")
        .arg(QString::fromLatin1(domain::modeKey(mode))).arg(robotId));
}

ConfigResult storageError()
{
    return {std::nullopt, QStringLiteral("无法定位本机应用数据目录。"), {}};
}

QJsonObject profileFields(const AppConfig &settings)
{
    const auto &mqtt = settings.mqtt;
    const auto &video = settings.video;
    QJsonObject videoFields{{"bindAddress", video.bindAddress}, {"port", video.port}};
    if (domain::hasOptionalVideo(settings.seat)) {
        videoFields.insert("enabled", video.operatorVideoEnabled());
    }
    return {
        {"mode", QString::fromLatin1(domain::modeKey(settings.mode))},
        {"seat", QString::fromLatin1(domain::seatKey(settings.seat))},
        {"mqtt", QJsonObject{{"host", mqtt.host}, {"port", mqtt.port}, {"robotId", mqtt.robotId},
                             {"connectTimeoutMs", mqtt.connectTimeoutMs}}},
        {"video", videoFields}
    };
}

} // namespace

ConfigResult loadConnectionProfile(domain::RunMode mode, int robotId)
{
    const auto defaults = connectionConfig(mode, robotId);
    if (!defaults.config) {
        return defaults;
    }
    const auto path = profilePath(mode, robotId);
    if (path.isEmpty()) {
        return storageError();
    }
    if (!QFileInfo::exists(path)) {
        return defaults;
    }
    QJsonObject fields;
    auto result = detail::readConfig(path, fields);
    if (!result.config) {
        return result;
    }
    // 红 1 恰好也是旧配置的缺省值。个人设置必须显式包含编号，不能靠缺省值匹配。
    const auto &settings = *result.config;
    if (settings.mode != mode || settings.seat != defaults.config->seat || settings.mqtt.robotId != robotId
        || !fields.value("mqtt").toObject().contains("robotId")) {
        return {std::nullopt, path + QStringLiteral("\n本机设置与所选环境、编号或席位不一致。"), result.revision};
    }
    result.config->permissions = {};
    return result;
}

ConfigResult saveConnectionProfile(const AppConfig &settings, const QByteArray &expectedRevision)
{
    const int robotId = settings.mqtt.robotId;
    const auto defaults = connectionConfig(settings.mode, robotId);
    if (!defaults.config || settings.seat != defaults.config->seat) {
        return {std::nullopt, QStringLiteral("当前选择已变化，请重开设置。"), {}};
    }
    const auto path = profilePath(settings.mode, robotId);
    if (path.isEmpty()) {
        return storageError();
    }
    return detail::saveConfig(path, profileFields(settings), expectedRevision);
}

} // namespace rm27::config
