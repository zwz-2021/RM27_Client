#include "ClientSession.h"

#include "SampleFreshness.h"
#include "protocol/CommonCommandCodec.h"

namespace rm27::application {

// 在定时刷新之间读取仍复核身份。返回查询时刻（会话单调时钟毫秒），不代替各包的收到时间。
std::optional<qint64> ClientSession::confirmedReadTimeMs() const
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected) {
        return std::nullopt;
    }
    const auto nowMs = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, nowMs)) {
        return std::nullopt;
    }
    return nowMs;
}

const domain::GameData *ClientSession::freshGameForIdentity() const
{
    const auto nowMs = confirmedReadTimeMs();
    return nowMs ? freshGame(basicState_, *nowMs) : nullptr;
}

std::optional<domain::BaseLogistics> ClientSession::baseLogistics() const
{
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs) {
        return std::nullopt;
    }
    const auto *units = freshSample(basicState_.units, *nowMs, slowSampleMs);
    return units ? domain::BaseLogistics::fromHealth(units->base_health) : std::nullopt;
}

bool ClientSession::hasCurrentLifeDynamic() const
{
    return dynamicLifeGeneration_ != 0 && dynamicLifeGeneration_ == lifeGeneration_;
}

std::optional<domain::ShotHeat> ClientSession::groundHeat() const
{
    const bool groundSeat = domain::isInfantryFieldSeat(seat_, robotId_) || domain::isHeavySeat(seat_, robotId_);
    if (!groundSeat || !hasCurrentLifeDynamic()) {
        return std::nullopt;
    }

    // 静态 1 Hz、动态 10 Hz。用同一时刻核对时效，保留实收小数。
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs) {
        return std::nullopt;
    }
    const auto &limit = basicState_.robotStatic.value->max_heat;
    const auto *dynamic = freshSample(basicState_.robotDynamic, *nowMs, fastSampleMs);
    if (!limit || !dynamic || !dynamic->current_heat) {
        return std::nullopt;
    }
    return domain::ShotHeat{*dynamic->current_heat, *limit};
}

std::optional<domain::HeavyResources> ClientSession::heavyResources() const
{
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs || !domain::isHeavySeat(seat_, robotId_)) {
        return std::nullopt;
    }

    const auto &robot = *basicState_.robotStatic.value;
    const auto *game = freshGame(basicState_, *nowMs);
    domain::HeavyResources resources;
    resources.common = domain::resourceBlock(game, robot);
    resources.life = robot.alive_state;
    resources.maxHealth = robot.max_health;
    if (staticFromCurrentRound_) {
        resources.expectedRespawnPrice = domain::heavyRespawnPrice(game, robot.level);
    }
    if (game && game->current_stage == domain::competitionStage) {
        resources.heal.remainingSeconds = game->stage_countdown_sec;
    }
    if (const auto *units = freshSample(basicState_.units, *nowMs, slowSampleMs)) {
        resources.heal.baseHealth = units->base_health;
        if (const auto base = domain::BaseLogistics::fromHealth(units->base_health)) {
            resources.baseRespawnBoost = base->acceleratesRespawn();
        }
    }
    if (const auto *logistics = freshSample(basicState_.logistics, *nowMs, slowSampleMs)) {
        resources.balance = logistics->remaining_economy;
    }

    // 旧生命的动态读数不参与判断。过期与从未收到需要给出不同原因。
    if (hasCurrentLifeDynamic()) {
        const auto &dynamic = basicState_.robotDynamic;
        if (const auto *report = freshSample(dynamic, *nowMs, fastSampleMs)) {
            resources.dynamic = *report;
        } else {
            resources.staleDynamic = dynamic.value.has_value();
        }
    }
    const auto &respawn = basicState_.robotRespawn;
    if (const auto *report = freshSample(respawn, *nowMs, slowSampleMs)) {
        resources.respawn = *report;
    } else {
        resources.staleRespawn = respawn.value.has_value();
    }
    return resources;
}

QString ClientSession::requestRespawn(quint64 generation, domain::Operation action,
                                      std::optional<quint32> confirmedCoins)
{
    using Action = domain::Operation;
    const bool paid = action == Action::ImmediateRespawn;
    if ((!paid && action != Action::ConfirmRespawn) || paid != confirmedCoins.has_value()) {
        return QStringLiteral("请选择免费复活或确认本次立即复活报价。");
    }
    if (const auto error = commandPrerequisiteError(action, generation); !error.isEmpty()) {
        return error;
    }
    // 等待付费结果时读条可能刚好走完。两条指令共用一次复活机会，不能交叠提交。
    for (const auto request : {Action::ImmediateRespawn, Action::ConfirmRespawn}) {
        if (commandStatus(request).observation == CommandObservation::Waiting) {
            return QStringLiteral("已提交复活，正在等待本机存活状态。");
        }
    }
    const auto resources = heavyResources();
    if (!resources) {
        return QStringLiteral("请等待当前重装身份。");
    }
    const auto block = paid ? resources->paidRespawnBlock() : resources->freeRespawnBlock();
    if (block != domain::ResourceBlock::None) {
        return QStringLiteral("当前复活条件不满足，请核对读条、许可和余额。");
    }
    if (paid && resources->respawn->gold_cost_for_respawn != confirmedCoins) {
        return QStringLiteral("立即复活报价已变化，请重新核对金币。");
    }
    // P-006。两种复活的零参数均省略，不用本机编号填充。
    return submitCommand(action, paid ? protocol::encodeImmediateRespawn() : protocol::encodeConfirmRespawn());
}

QString ClientSession::checkRemoteHeal(quint64 generation, quint32 confirmedCoins) const
{
    constexpr auto action = domain::Operation::RemoteHeal;
    if (const auto error = commandPrerequisiteError(action, generation); !error.isEmpty()) {
        return error;
    }
    if (commandStatus(action).observation == CommandObservation::Waiting) {
        return QStringLiteral("本次远程回血仍在等待同步。");
    }
    const auto resources = heavyResources();
    if (!resources || resources->remoteHealBlock() != domain::ResourceBlock::None) {
        return QStringLiteral("请核对存活、脱战、远程回血许可、比赛剩余时间与后勤余额。");
    }
    if (resources->heal.price() != confirmedCoins) {
        return QStringLiteral("远程回血费用已变化，请按最新报价重新确认。");
    }
    return {};
}

QString ClientSession::requestRemoteHeal(quint64 generation, quint32 confirmedCoins)
{
    if (const auto error = checkRemoteHeal(generation, confirmedCoins); !error.isEmpty()) {
        return error;
    }
    // P-006 传基准百分比。基地后勤系数由服务器在生效时应用，不能在发包前重复折算。
    return submitCommand(domain::Operation::RemoteHeal, protocol::encodeRemoteHeal());
}

std::optional<unsigned> ClientSession::assemblyDifficultyTimeLimit() const
{
    if (!domain::isHeavySeat(seat_, robotId_)) {
        return std::nullopt;
    }
    return domain::assemblyDifficultyTimeLimit(freshGameForIdentity());
}

std::optional<ClientSession::AssemblyProgress> ClientSession::assemblyProgress() const
{
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs || !domain::isHeavySeat(seat_, robotId_)) {
        return std::nullopt;
    }

    // 只借用本次查询中的有效样本。新局静态等级到达前不沿用上一局的值。
    domain::AssemblyInputs inputs;
    inputs.game = freshGame(basicState_, *nowMs);
    inputs.logistics = freshSample(basicState_.logistics, *nowMs, slowSampleMs);
    inputs.core = freshSample(basicState_.techCoreMotionState, *nowMs, slowSampleMs);
    inputs.modules = freshSample(basicState_.robotModule, *nowMs, slowSampleMs);
    inputs.moduleStale = basicState_.robotModule.value && !inputs.modules;
    inputs.installationNotice = basicState_.receivedModularLauncherInstalled;
    if (staticFromCurrentRound_) {
        inputs.reportedLevel = basicState_.robotStatic.value->level;
    }
    return domain::readAssemblyProgress(inputs);
}

std::optional<ClientSession::AssemblyPrerequisites> ClientSession::assemblyPrerequisites() const
{
    const auto progress = assemblyProgress();
    if (!progress) {
        return std::nullopt;
    }
    return progress->prerequisites;
}

std::optional<domain::AssemblyPrerequisite> ClientSession::assemblyPrerequisite(std::uint32_t targetDifficulty) const
{
    const auto levels = assemblyPrerequisites();
    if (!levels) {
        return std::nullopt;
    }
    if (!domain::validAssemblyDifficulty(targetDifficulty)) {
        return domain::AssemblyPrerequisite::Unknown;
    }
    return (*levels)[targetDifficulty - 1];
}

} // namespace rm27::application
