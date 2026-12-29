#include "ConnectionPicker.h"

#include "domain/ConnectionKeys.h"
#include "domain/ConnectionTarget.h"
#include "domain/VideoAccess.h"
#include "presentation/OperationPermissions.h"

#include <utility>

namespace rm27::client {
namespace {

QString seatTitle(domain::OperatorSeat seat)
{
    switch (seat) {
    case domain::OperatorSeat::Heavy: return QStringLiteral("重装席");
    case domain::OperatorSeat::Infantry: return QStringLiteral("步兵席");
    case domain::OperatorSeat::Commander: return QStringLiteral("指挥席");
    case domain::OperatorSeat::Unspecified: break;
    }
    return {};
}

QString endpointText(const config::AppConfig &settings)
{
    const auto &video = settings.video;
    const auto udp = domain::receivesVideo(settings.seat, settings.mode, video.operatorVideoEnabled())
        ? QStringLiteral("UDP %1:%2").arg(video.bindAddress).arg(video.port)
        : QStringLiteral("图传关闭");
    return QStringLiteral("MQTT %1:%2    ·    %3").arg(settings.mqtt.host).arg(settings.mqtt.port).arg(udp);
}

QString staleFormError()
{
    return QStringLiteral("所选对象或设置已变化，请重开设置后再试。");
}

} // namespace

QVariantMap connectionParameters(const config::AppConfig &settings)
{
    return {
        {"host", settings.mqtt.host}, {"port", settings.mqtt.port},
        {"timeoutMs", settings.mqtt.connectTimeoutMs}, {"bindAddress", settings.video.bindAddress},
        {"videoPort", settings.video.port}, {"optionalVideo", domain::hasOptionalVideo(settings.seat)},
        {"videoEnabled", domain::receivesVideo(settings.seat, settings.mode, settings.video.operatorVideoEnabled())}
    };
}

ConnectionPicker::ConnectionPicker(std::optional<config::ConfigResult> sample)
    : sample_(std::move(sample))
{
    choose(false, false, -1);
}

QStringList ConnectionPicker::targets() const
{
    QStringList names;
    for (const auto &target : domain::connectionTargets) {
        names.append(QString::fromUtf8(target.title));
    }
    return names;
}

QStringList ConnectionPicker::targetSeats() const
{
    QStringList seats;
    for (const auto &target : domain::connectionTargets) {
        seats.append(QString::fromLatin1(domain::seatKey(target.seat)));
    }
    return seats;
}

void ConnectionPicker::choose(bool simulation, bool blue, int index)
{
    if (connected_) {
        return;
    }
    profile_ = {};
    const bool valid = index >= 0 && index < static_cast<int>(domain::connectionTargets.size());
    selection_ = {{"simulation", simulation}, {"blue", blue}, {"index", valid ? index : -1},
                  {"ready", false}, {"canEdit", false}, {"error", QString{}}, {"summary", QString{}},
                  {"endpoints", QString{}}, {"token", QString::number(++generation_)}};
    const auto mode = simulation ? domain::RunMode::Simulation : domain::RunMode::Official;
    if (sample_ && !sample_->config) {
        selection_["error"] = sample_->error;
    } else if (valid) {
        const auto &target = domain::connectionTargets[index];
        const auto id = target.robotId(blue ? domain::Team::Blue : domain::Team::Red);
        selection_["robotId"] = id;
        const auto seat = seatTitle(target.seat);
        const auto team = blue ? QStringLiteral("蓝方") : QStringLiteral("红方");
        const bool readOnly = target.seat == domain::OperatorSeat::Infantry;
        selection_["access"] = QStringLiteral("%1 · %2 · %3").arg(team, seat).arg(id);
        selection_["readOnly"] = readOnly;
        selection_["summary"] = QStringLiteral("%1 · %2    /    %3    /    编号 %4")
            .arg(team, QString::fromUtf8(target.title), readOnly ? seat + QStringLiteral(" · 只读") : seat).arg(id);
        readTarget(mode, id);
    } else {
        // 未选对象只展示环境默认地址，不能读取或借用某个对象的本机许可。
        const auto defaults = config::networkDefaults(mode);
        selection_["defaults"] = QVariantMap{{"host", defaults.mqtt.host}, {"port", defaults.mqtt.port},
                                              {"bindAddress", defaults.video.bindAddress},
                                              {"videoPort", defaults.video.port}};
    }
    emit selectionChanged();
}

void ConnectionPicker::readTarget(domain::RunMode mode, int robotId)
{
    profile_ = config::loadConnectionProfile(mode, robotId);
    selection_["canEdit"] = profile_.config.has_value() || !profile_.revision.isEmpty();
    if (!profile_.config) {
        selection_["error"] = profile_.error;
        return;
    }
    auto &settings = *profile_.config;
    // 开发样例只为尚未保存的同一身份提供参数，不能替换本机设置或授予许可。
    if (profile_.revision.isEmpty() && sample_ && sample_->config && sample_->config->mode == mode
        && sample_->config->mqtt.robotId == robotId && sample_->config->seat == settings.seat) {
        settings.mqtt = sample_->config->mqtt;
        settings.video = sample_->config->video;
        settings.window = sample_->config->window;
    }
    selection_["ready"] = true;
    selection_["endpoints"] = endpointText(settings);
    selection_["form"] = connectionParameters(settings);
    selection_["permissions"] = presentation::permissionRows(settings.seat, [&](domain::Operation action) {
        return settings.permissions.allows(action, settings.seat, robotId);
    });
}

bool ConnectionPicker::canEdit(const QString &token) const
{
    return !connected_ && selection_.value("canEdit").toBool() && token == selection_.value("token").toString();
}

QString ConnectionPicker::storeSettings(const config::AppConfig &settings)
{
    const auto saved = config::saveConnectionProfile(settings, profile_.revision);
    if (!saved.config) {
        return saved.error;
    }
    choose(selection_.value("simulation").toBool(), selection_.value("blue").toBool(), selection_.value("index").toInt());
    return profile_.error;
}

QString ConnectionPicker::saveSettings(const QString &token, const QVariantMap &form)
{
    if (!canEdit(token) || !profile_.config) {
        return staleFormError();
    }
    // 只转换表单文本，所有数值范围、地址语法及身份校验集中在 config。
    auto settings = *profile_.config;
    settings.mqtt.host = form.value("host").toString().trimmed();
    settings.mqtt.port = form.value("port").toString().toInt();
    settings.mqtt.connectTimeoutMs = form.value("timeoutMs").toString().toInt();
    settings.video.bindAddress = form.value("bindAddress").toString().trimmed();
    settings.video.port = form.value("videoPort").toString().toInt();
    if (domain::hasOptionalVideo(settings.seat)) {
        settings.video.simulationPreview = form.value("videoEnabled").toBool();
    }
    const auto actions = form.value("actions").toStringList();
    if (!actions.isEmpty() && !form.value("verified").toBool()) {
        return QStringLiteral("请逐项核对本环境、本机编号和已获授权的操作。");
    }
    if (const auto error = config::setPermissionActions(settings, actions); !error.isEmpty()) {
        return error;
    }
    return storeSettings(settings);
}

QString ConnectionPicker::resetSettings(const QString &token)
{
    if (!canEdit(token)) {
        return staleFormError();
    }
    const auto mode = selection_.value("simulation").toBool() ? domain::RunMode::Simulation : domain::RunMode::Official;
    const auto defaults = config::connectionConfig(mode, selection_.value("robotId").toInt());
    return defaults.config ? storeSettings(*defaults.config) : defaults.error;
}

void ConnectionPicker::confirm()
{
    if (connected_ || !profile_.config) {
        return;
    }
    // 其他窗口可能已经修改端点或撤销许可。不能拿旧表单连接，也不能静默改用新设置。
    const auto &settings = *profile_.config;
    const auto latest = config::loadConnectionProfile(settings.mode, settings.mqtt.robotId);
    if (!latest.config || latest.revision != profile_.revision) {
        profile_ = {};
        selection_["ready"] = false;
        selection_["canEdit"] = false;
        selection_["error"] = QStringLiteral("本机设置已经变化，请重新选择连接对象并核对。");
        emit selectionChanged();
        return;
    }
    connected_ = true;
    emit connectionRequested();
}

void ConnectionPicker::clearTarget()
{
    connected_ = false;
    choose(selection_.value("simulation").toBool(), selection_.value("blue").toBool(), -1);
}

} // namespace rm27::client
