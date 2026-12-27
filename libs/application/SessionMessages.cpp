#include "ClientSession.h"

#include "SampleFreshness.h"

#include <cmath>
#include <variant>

namespace rm27::application {

ClientSession::Reception ClientSession::prepareReception(qint64 ageMs)
{
    const auto nowMs = receiveClock_.elapsed();
    const auto receivedAtMs = nowMs - qMax<qint64>(0, ageMs);
    const bool ready = freshIdentity(basicState_.robotStatic, robotId_, nowMs);
    if (ready) {
        return {dataGeneration_, nowMs, receivedAtMs, true, refreshSeatReadings(basicState_, nowMs)};
    }

    // 同号身份可能在定时器前恢复，先清掉上一段身份下的读数。己方基地也依赖接收方。
    bool changed = basicState_.clearSeatReadings();
    if (domain::isHeavySeat(seat_, robotId_)) {
        changed |= basicState_.robotModule.clear();
    }
    changed |= basicState_.units.clear();
    if (domain::isOperatorSeat(seat_, robotId_)) {
        changed |= refreshAge(basicState_.robotStatic, nowMs, slowSampleMs);
    }
    return {dataGeneration_, nowMs, receivedAtMs, false, changed};
}

void ClientSession::finishReading(const Reception &reception, bool changed)
{
    if ((changed || reception.readingsChanged) && reception.generation == dataGeneration_) {
        emit basicStateChanged();
    }
}

void ClientSession::acceptBasicMessage(const domain::BasicMessage &message, qint64 ageMs)
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected) {
        return;
    }

    const auto reception = prepareReception(ageMs);
    if (const auto *block = std::get_if<domain::CustomByteBlock>(&message)) {
        acceptByteBlock(*block, reception);
        return;
    }
    if (dispatchSeatMessage(message, reception)) {
        return;
    }

    bool changed = false;
    if (const auto *position = std::get_if<domain::RobotPosition>(&message)) {
        changed = acceptPosition(*position, reception);
    } else if (const auto *buff = std::get_if<domain::Buff>(&message)) {
        changed = acceptBuff(*buff, reception);
    } else {
        changed = updateBasicReading(message, reception);
    }
    finishReading(reception, changed);
}

bool ClientSession::updateBasicReading(const domain::BasicMessage &message, const Reception &reception)
{
    const auto *game = std::get_if<domain::GameData>(&message);
    const auto *robot = std::get_if<domain::RobotStaticData>(&message);
    if (game || robot) {
        // 覆盖旧值前检查上一次控制条件是否已过期。焦点回调可能同步停止或替换连接。
        heavyControlInput_.revalidate();
        if (reception.generation != dataGeneration_) {
            return false;
        }
        if (game) {
            acceptGame(*game, reception.receivedAtMs, reception.nowMs);
        } else {
            acceptIdentity(*robot, reception.identityReady, reception.receivedAtMs, reception.nowMs);
        }
        return true;
    }

    // 基础报文到达时仍通知工作台。未确认身份时不写入无归属的业务值。
    if (!reception.identityReady) {
        return true;
    }
    if (const auto *dynamic = std::get_if<domain::RobotDynamicData>(&message)) {
        return acceptDynamic(*dynamic, reception);
    }
    if (const auto *event = std::get_if<domain::EventData>(&message)) {
        acceptEvent(*event, reception.receivedAtMs);
    } else if (const auto *penalty = std::get_if<domain::PenaltyInfo>(&message)) {
        if (domain::isOperatorSeat(seat_, robotId_)) {
            basicState_.penaltyInfo = {*penalty, false, reception.receivedAtMs};
        }
    } else {
        updatePeriodicReading(message, reception);
    }
    return true;
}

void ClientSession::updatePeriodicReading(const domain::BasicMessage &message, const Reception &reception)
{
    const auto save = [&](auto &sample, const auto &report) {
        sample = {report, reception.expired(slowSampleMs), reception.receivedAtMs};
    };
    if (const auto *units = std::get_if<domain::GlobalUnitData>(&message)) {
        save(basicState_.units, *units);
    } else if (const auto *logistics = std::get_if<domain::LogisticsData>(&message)) {
        save(basicState_.logistics, *logistics);
    } else if (const auto *mechanism = std::get_if<domain::GlobalSpecialMechanismData>(&message)) {
        save(basicState_.globalSpecialMechanism, *mechanism);
    } else if (const auto *modules = std::get_if<domain::RobotModuleData>(&message)) {
        save(basicState_.robotModule, *modules);
    } else if (const auto *injury = std::get_if<domain::RobotInjuryData>(&message)) {
        save(basicState_.robotInjury, *injury);
    } else if (const auto *respawn = std::get_if<domain::RobotRespawnData>(&message)) {
        save(basicState_.robotRespawn, *respawn);
    }
}

bool ClientSession::acceptDynamic(const domain::RobotDynamicData &report, const Reception &reception)
{
    // §2.2.11。直接数据源可能绕过解码器，遇到非有限数时也要保留旧样本和原时间。
    if (report.last_projectile_fire_rate && !std::isfinite(*report.last_projectile_fire_rate)) {
        setDiagnostic(QStringLiteral("已丢弃 RobotDynamicStatus 坏包，上一次弹丸射速必须为有限数值。"));
        return false;
    }
    basicState_.robotDynamic = {report, reception.expired(fastSampleMs), reception.receivedAtMs};
    // 保留独立读数，只有当前存活期收到的样本才参与上限对照和资源许可判断。
    dynamicLifeGeneration_ = basicState_.robotStatic.value->activeOnField() ? lifeGeneration_ : 0;
    return true;
}

} // namespace rm27::application
