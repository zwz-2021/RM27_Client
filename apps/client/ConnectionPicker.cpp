#include "ConnectionPicker.h"

#include "domain/ConnectionTarget.h"
#include "domain/VideoAccess.h"

#include <utility>

namespace rm27::client {
namespace {

QString seatTitle(domain::OperatorSeat seat)
{
    switch (seat) {
    case domain::OperatorSeat::Heavy: return QStringLiteral("重装席");
    case domain::OperatorSeat::Infantry: return QStringLiteral("步兵席 · 只读");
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

} // namespace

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

void ConnectionPicker::choose(bool simulation, bool blue, int index)
{
    settings_.reset();
    const bool valid = index >= 0 && index < static_cast<int>(domain::connectionTargets.size());
    selection_ = {{"simulation", simulation}, {"blue", blue}, {"index", valid ? index : -1},
                  {"ready", false}, {"error", QString{}}, {"summary", QString{}}, {"endpoints", QString{}}};
    if (sample_ && !sample_->config) {
        selection_["error"] = sample_->error;
    } else if (valid) {
        const auto &target = domain::connectionTargets[index];
        const auto id = target.robotId(blue ? domain::Team::Blue : domain::Team::Red);
        const auto mode = simulation ? domain::RunMode::Simulation : domain::RunMode::Official;
        const auto result = config::loadConnectionProfile(mode, id);
        settings_ = result.config;
        selection_["error"] = result.error;
        if (settings_) {
            // 开发样例只对同环境、同编号提供网络和窗口参数。旧许可不随文件导入。
            if (sample_ && sample_->config->mode == mode && sample_->config->mqtt.robotId == id
                && sample_->config->seat == target.seat) {
                settings_->mqtt = sample_->config->mqtt;
                settings_->video = sample_->config->video;
                settings_->window = sample_->config->window;
            }
            selection_["ready"] = true;
            selection_["robotId"] = id;
            selection_["summary"] = QStringLiteral("%1 · %2    /    %3    /    编号 %4")
                .arg(blue ? QStringLiteral("蓝方") : QStringLiteral("红方"),
                     QString::fromUtf8(target.title), seatTitle(target.seat)).arg(id);
            selection_["endpoints"] = endpointText(*settings_);
        }
    }
    emit selectionChanged();
}

void ConnectionPicker::confirm()
{
    if (settings_) {
        emit connectionRequested();
    }
}

void ConnectionPicker::clearTarget()
{
    choose(selection_.value("simulation").toBool(), selection_.value("blue").toBool(), -1);
}

} // namespace rm27::client
