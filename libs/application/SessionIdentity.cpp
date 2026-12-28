#include "ClientSession.h"

#include "SampleFreshness.h"

namespace rm27::application {

void ClientSession::acceptIdentity(const domain::RobotStaticData &robot, bool previousReady,
                                   qint64 receivedAtMs, qint64 nowMs)
{
    // §2.2.10。由实收编号绑定本机，不能用血量或机器人类型推定身份。
    if (robot.robot_id != static_cast<std::uint32_t>(robotId_)) {
        rejectIdentity(robot);
        return;
    }

    rejectedRobotStatic_.reset();
    if (!previousReady) {
        clearCommands();
        // 同号身份也可能隔了一个过期窗口。旧草稿和动态数据不能跨过这段空白。
        draftGeneration_ = nextLocalId();
        ++lifeGeneration_;
    }
    auto &sample = basicState_.robotStatic;
    sample = {robot, false, receivedAtMs};
    refreshAge(sample, nowMs, slowSampleMs);
    if (!sample.stale) {
        observeLife(robot, receivedAtMs);
    }
    staticFromCurrentRound_ = true;

    const auto generation = dataGeneration_;
    heavyControlInput_.revalidate();
    if (generation != dataGeneration_) {
        return;
    }
    if (sample.stale) {
        basicState_.clearSeatReadings();
    }
    if (diagnostic_.startsWith(QStringLiteral("静态身份"))) {
        setDiagnostic({});
    }
}

void ClientSession::observeLife(const domain::RobotStaticData &robot, qint64 receivedAtMs)
{
    if (!robot.activeOnField()) {
        dynamicLifeGeneration_ = 0;
    }
    // 只有明确战亡后又确认存活，才进入下一次生命。进度完成或状态缺失都不代表复活。
    if (robot.reportsDeath() && !observedDead_) {
        observedDead_ = true;
        if (domain::isHeavySeat(seat_, robotId_)) {
            draftGeneration_ = nextLocalId();
            stopHealOnDeath(receivedAtMs);
            heavyControlInput_.clear();
        }
    } else if (observedDead_ && robot.reportsAlive()) {
        basicState_.robotInjury = {};
        basicState_.robotRespawn = {};
        observedDead_ = false;
        if (domain::isHeavySeat(seat_, robotId_)) {
            ++lifeGeneration_;
            draftGeneration_ = nextLocalId();
            basicState_.robotDynamic = {};
            if (robot.activeOnField()) {
                const auto detail = QStringLiteral("已同步本机在场存活，金币变化请核对后勤读数。");
                observeCommand(domain::Operation::ConfirmRespawn, receivedAtMs, detail);
                observeCommand(domain::Operation::ImmediateRespawn, receivedAtMs, detail);
            }
        }
    }
}

void ClientSession::rejectIdentity(const domain::RobotStaticData &robot)
{
    clearAttributedReadings();
    rejectedRobotStatic_ = robot;
    basicState_.robotDynamic = {};
    basicState_.robotModule = {};
    basicState_.robotStatic = {};
    const auto receivedId = robot.robot_id ? QString::number(*robot.robot_id) : QStringLiteral("未提供");
    setDiagnostic(QStringLiteral("静态身份未提供或不匹配：配置机器人 %1，收到 %2；等待身份一致的数据。")
                      .arg(robotId_).arg(receivedId));
}

void ClientSession::clearAttributedReadings()
{
    // 错身份和换局都会失去这些读数的归属，比赛时钟仍由 GameStatus 独立更新。
    clearCommands();
    heavyControlInput_.clear();
    basicState_.clearSeatReadings();
    basicState_.units.clear();
    basicState_.logistics.clear();
    basicState_.globalSpecialMechanism = {};
    basicState_.clearEvents();
    basicState_.robotInjury = {};
    basicState_.robotRespawn = {};
    observedDead_ = false;
}

} // namespace rm27::application
