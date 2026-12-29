#include "ClientViewModel.h"

#include "ConnectionNames.h"
#include "DisplayText.h"
#include "ReadingFields.h"
#include "domain/ConnectionTarget.h"
#include "domain/VideoAccess.h"

#include <utility>

namespace rm27::presentation {

namespace {

template<class T>
QString sampleState(const domain::BasicSample<T> &sample)
{
    if (!sample.value) {
        return QStringLiteral("missing");
    }
    return sample.stale ? QStringLiteral("stale") : QStringLiteral("fresh");
}

QString identityState(const application::ClientSession &session)
{
    if (session.identityRejected()) {
        return session.rejectedRobotId() ? QStringLiteral("mismatch") : QStringLiteral("missing_id");
    }
    const auto &sample = session.basicState().robotStatic;
    // P-003 先按实收编号认定身份。类型冲突单独给出，不改变连接编号。
    return fresh(sample) ? QStringLiteral("matched") : sampleState(sample);
}

} // namespace

void ClientViewModel::refreshSessionReading()
{
    const bool mqtt = mode_ && !preview();
    const auto connection = session_.connectionState();
    QVariantMap reading{
        {QStringLiteral("mode"), modeName(mode_)},
        {QStringLiteral("seat"), seatName(session_.seat())},
        {QStringLiteral("connection"), connectionName(connection)},
        {QStringLiteral("active"), active()},
        {QStringLiteral("subscriptionsReady"), mqtt && connection == domain::ConnectionState::Connected},
        {QStringLiteral("detail"), connectionDetail()},
        {QStringLiteral("videoReception"), videoReception()}
    };
    if (mqtt) {
        const auto &state = session_.basicState();
        reading.insert(QStringLiteral("configuredRobotId"), configuredRobotId());
        if (const auto *target = domain::connectionTargetFor(configuredRobotId());
            target && target->seat == session_.seat()) {
            const bool blue = target->robotId(domain::Team::Blue) == configuredRobotId();
            reading.insert(QStringLiteral("team"), blue ? QStringLiteral("blue") : QStringLiteral("red"));
            reading.insert(QStringLiteral("target"), QString::fromUtf8(target->title));
        }
        const auto identity = identityState(session_);
        reading.insert(QStringLiteral("identity"), identity);
        reading.insert(QStringLiteral("game"), sampleState(state.game));
        // 公开每项通用阻断原因，空串仍需在下单时检查业务条件。步兵为空表。
        QVariantMap accessErrors;
        for (const auto &spec : domain::operationSpecs) {
            if (spec.seat == session_.seat()) {
                accessErrors.insert(QString::fromLatin1(spec.key), session_.operationAccessError(spec.action));
            }
        }
        reading.insert(QStringLiteral("accessErrors"), accessErrors);
        if (commanderSeat()) {
            const auto generation = session_.draftGeneration();
            reading.insert(QStringLiteral("mapClickError"), session_.mapClickPrerequisiteError(generation));
            using Action = domain::Operation;
            QVariantMap dartErrors;
            for (const auto action : {Action::DartTarget, Action::DartGate, Action::DartLaunch}) {
                const auto *spec = domain::operationSpec(action);
                dartErrors.insert(QString::fromLatin1(spec->key), session_.dartPrerequisiteError(action, generation));
            }
            reading.insert(QStringLiteral("dartErrors"), dartErrors);
        }
        const auto *robot = fresh(state.robotStatic);
        // 只供本机读数和画面选择展示时机，不授予任何操作权限。
        reading.insert(QStringLiteral("identityReady"), connection == domain::ConnectionState::Connected
                       && identity == QStringLiteral("matched") && robot && !robot->hasTypeMismatch());
        if (robot) {
            addField(reading, QStringLiteral("reportedRobotId"), robot->robot_id);
            reading.insert(QStringLiteral("typeMismatch"), robot->hasTypeMismatch());
        } else {
            addField(reading, QStringLiteral("reportedRobotId"), session_.rejectedRobotId());
        }
    }
    if (sessionReading_ != reading) {
        sessionReading_ = std::move(reading);
        emit sessionReadingChanged();
    }
}

QString ClientViewModel::modeText() const
{
    if (!mode_) {
        return QStringLiteral("未确定（配置错误）");
    }
    switch (*mode_) {
    case domain::RunMode::Official: return QStringLiteral("官方接入 · 设备未验证");
    case domain::RunMode::Simulation: return QStringLiteral("外部模拟器 · MQTT");
    case domain::RunMode::Preview: return QStringLiteral("内置心跳预览");
    }
    return QStringLiteral("未知模式");
}

QString ClientViewModel::connectionText() const
{
    switch (session_.connectionState()) {
    case domain::ConnectionState::Disconnected: return QStringLiteral("已停止");
    case domain::ConnectionState::Connecting: return QStringLiteral("连接中");
    case domain::ConnectionState::Subscribing: return QStringLiteral("Broker 已连接 · 正在订阅");
    case domain::ConnectionState::Connected:
        if (preview()) {
            return QStringLiteral("预览运行中");
        }
        return session_.hasDeniedSubscriptions() ? QStringLiteral("部分订阅就绪") : QStringLiteral("订阅就绪");
    case domain::ConnectionState::RetryWaiting: return QStringLiteral("等待重连");
    case domain::ConnectionState::Unavailable: return QStringLiteral("连接不可用");
    }
    return QStringLiteral("未知状态");
}

QString ClientViewModel::connectionDetail() const
{
    return session_.connectionDetail();
}

bool ClientViewModel::active() const
{
    return session_.active();
}

bool ClientViewModel::canStart() const
{
    return mode_.has_value() && !active() && !session_.retired();
}

bool ClientViewModel::hasSnapshot() const
{
    return session_.hasSnapshot();
}

bool ClientViewModel::preview() const
{
    return mode_ == domain::RunMode::Preview;
}

QString ClientViewModel::sourceText() const
{
    return mode_ ? session_.sourceDescription() : QStringLiteral("连接配置未加载");
}

QString ClientViewModel::seatText() const
{
    if (!mode_ || preview()) {
        return {};
    }
    if (heavySeat() || commanderSeat()) {
        const auto name = heavySeat() ? QStringLiteral("重装") : QStringLiteral("指挥");
        for (const auto &spec : domain::operationSpecs) {
            if (!spec.protocolGap && session_.hasOperationGrant(spec.action)) {
                return QStringLiteral("本地席位 · %1（按许可操作）").arg(name);
            }
        }
        return QStringLiteral("本地席位 · %1（只读）").arg(name);
    }
    return infantrySeat() ? QStringLiteral("本地席位 · 步兵（只读）")
                          : QStringLiteral("本地席位 · 未指定（只读）");
}

bool ClientViewModel::heavySeat() const
{
    return mode_.has_value() && !preview() && session_.seat() == domain::OperatorSeat::Heavy;
}

bool ClientViewModel::commanderSeat() const
{
    return mode_.has_value() && !preview() && session_.seat() == domain::OperatorSeat::Commander;
}

bool ClientViewModel::videoReception() const
{
    return domain::receivesVideo(session_.seat(), mode_, operatorVideoEnabled_);
}

bool ClientViewModel::infantrySeat() const
{
    return mode_.has_value() && !preview() && session_.seat() == domain::OperatorSeat::Infantry;
}

QVariantList ClientViewModel::receiverChoices() const
{
    QVariantList choices;
    for (const int id : domain::mqttRobotIds) {
        const auto identity = domain::identifyRobot(id).value();
        const QString team = identity.team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
        const QString label = QStringLiteral("%1 · ID %2 · %3").arg(team).arg(id).arg(roleName(identity.role));
        choices.append(QVariantMap{{"id", id}, {"label", label}});
    }
    return choices;
}

void ClientViewModel::setPersonalConfigEditor(QString path, std::function<QString(int)> save)
{
    personalConfigPath_ = std::move(path);
    saveConfig_ = std::move(save);
    emit personalConfigPathChanged();
}

void ClientViewModel::saveInfantryConfig(int robotId)
{
    if (heavySeat()) {
        configFeedback_ = QStringLiteral("不能用步兵接收设置覆盖重装席位配置。");
    } else if (commanderSeat()) {
        configFeedback_ = QStringLiteral("不能用步兵接收设置覆盖指挥席位配置。");
    } else if (!saveConfig_) {
        configFeedback_ = preview()
            ? QStringLiteral("预览不支持更换接收编号。")
            : QStringLiteral("请点「断开并重选」，在选机页选择阵营和连接对象。");
    } else if (active()) {
        configFeedback_ = QStringLiteral("请先停止数据源，再保存接收配置。");
    } else {
        // 回调负责写个人文件并在成功后更新停机身份，保存失败仍提示当前有效编号。
        const auto error = saveConfig_(robotId);
        configFeedback_ = error.isEmpty()
            ? QStringLiteral("已保存步兵只读配置。下次连接使用 clientID %1。").arg(robotId)
            : QStringLiteral("保存失败，仍使用 clientID %1。\n%2").arg(configuredRobotId()).arg(error);
    }
    emit configFeedbackChanged();
}

QString ClientViewModel::actionFeedback() const
{
    return session_.actionFeedback();
}

QString ClientViewModel::diagnosticText() const
{
    return session_.diagnostic();
}

QString ClientViewModel::sequenceText() const
{
    return hasSnapshot() ? QString::number(session_.snapshot().sequence) : missing;
}

QString ClientViewModel::elapsedText() const
{
    return hasSnapshot() ? QStringLiteral("%1 s").arg(session_.snapshot().elapsedSeconds) : missing;
}

QString ClientViewModel::startupError() const
{
    return startupError_;
}

QString ClientViewModel::logPath() const
{
    return logPath_;
}

QString ClientViewModel::logWriteError() const
{
    return logWriteError_;
}

void ClientViewModel::setLogWriteError(const QString &detail)
{
    if (detail.isEmpty() || !logWriteError_.isEmpty()) {
        return;
    }
    logWriteError_ = detail;
    emit logWriteErrorChanged();
}

void ClientViewModel::start()
{
    if (canStart()) {
        session_.start();
    }
}

void ClientViewModel::stop()
{
    session_.stop();
}

void ClientViewModel::disconnectAndReselect()
{
    if (!mode_ || preview() || session_.retired()) {
        return;
    }
    const bool wasStopped = canStart();
    session_.retire();
    if (wasStopped) {
        emit stateChanged();
    }
    emit reselectionRequested();
}

void ClientViewModel::requestBusinessAction()
{
    session_.requestBusinessAction();
}

} // namespace rm27::presentation
