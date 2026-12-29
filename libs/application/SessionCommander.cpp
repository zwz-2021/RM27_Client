#include "ClientSession.h"

#include "SampleFreshness.h"
#include "protocol/BasicCodec.h"

namespace rm27::application {
namespace {

QString sentryBlockText(domain::SentryBlock block)
{
    using Block = domain::SentryBlock;
    switch (block) {
    case Block::None: return {};
    case Block::UnknownCommand: return QStringLiteral("未定义的哨兵干预编号。");
    case Block::NotVerified: return QStringLiteral("请先核对实际控制方式和官方侧操作条件。");
    case Block::ModeMismatch: return QStringLiteral("核对的控制方式与本局实收不符，请重新核实方式和附加费。");
    case Block::MissingHealth: return QStringLiteral("请等待有效的己方哨兵血量。");
    case Block::StillAlive: return QStringLiteral("哨兵仍有血量，不能申请复活。");
    case Block::NoHealth: return QStringLiteral("哨兵血量为零，当前操作不可用。");
    case Block::InvalidTiming: return QStringLiteral("姿态核对时长超出本局范围。");
    case Block::SwitchingTooSoon: return QStringLiteral("官方姿态切换冷却尚未结束。");
    case Block::PoweredLimitReached: return QStringLiteral("该强化姿态的本局累计额度已用完。");
    case Block::MissingPosture: return QStringLiteral("请等待完整且无冲突的姿态同步。");
    case Block::AlreadyMatches: return QStringLiteral("当前姿态和强化标记已相符。");
    case Block::MissingCost: return QStringLiteral("缺少有效计价，请核对实际费用及本局时钟。");
    case Block::MissingBalance: return QStringLiteral("请等待本局有效的剩余金币。");
    case Block::InsufficientCoins: return QStringLiteral("余额不足以支付本次操作和干预附加费。");
    }
    return QStringLiteral("哨兵操作条件未知。");
}

} // namespace

domain::SentrySelectionWindow ClientSession::sentrySelectionWindow() const
{
    if (!domain::isCommanderSeat(seat_, robotId_)) {
        return domain::SentrySelectionWindow::Unknown;
    }
    return domain::sentrySelectionWindow(freshGameForIdentity());
}

std::optional<domain::SentryIntervention> ClientSession::sentryIntervention() const
{
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs || !domain::isCommanderSeat(seat_, robotId_)) {
        return std::nullopt;
    }

    // 姿态、弹量和金币独立同步，任一缺项不抹掉其他已知条件。
    domain::SentryIntervention intervention;
    intervention.syncedMode = sentryModeReport().comparableMode();
    if (const auto *posture = freshSample(basicState_.sentryStatus, *nowMs, slowSampleMs)) {
        intervention.postureReport = *posture;
    }
    const auto &units = basicState_.units;
    if (const auto *report = freshSample(units, *nowMs, slowSampleMs)) {
        intervention.stock = domain::SentryIntervention::Stock::fromReport(*report);
    } else {
        intervention.stockStale = units.value.has_value();
    }
    if (const auto *logistics = freshSample(basicState_.logistics, *nowMs, slowSampleMs)) {
        intervention.balance = logistics->remaining_economy;
    }

    const auto *game = freshGame(basicState_, *nowMs);
    intervention.supplyIfUnclaimed = domain::sentrySupplyIfUnclaimed(game);
    if (game && game->current_stage == domain::competitionStage) {
        intervention.heal.remainingSeconds = game->stage_countdown_sec;
    }
    return intervention;
}

QString ClientSession::sentryInterventionError(quint64 generation) const
{
    // 赛中干预独立于准备阶段的方式选择。即使已收到方式同步，也要核对本席干预许可。
    return commandPrerequisiteError(domain::Operation::SentryControl, generation);
}

bool ClientSession::sentryPostureRequestCoolingDown() const
{
    constexpr auto interval = std::chrono::seconds(domain::SentryIntervention::postureCooldownSeconds);
    return lastPostureRequest_ && CommandClock::now() - *lastPostureRequest_ < interval;
}

QString ClientSession::checkSentryControl(quint64 generation, const domain::SentryOrder &order) const
{
    constexpr auto action = domain::Operation::SentryControl;
    if (const auto error = sentryInterventionError(generation); !error.isEmpty()) {
        return error;
    }
    const auto pending = commandStatus(action, order.commandId);
    if (pending.observation == CommandObservation::Waiting) {
        return QStringLiteral("同号哨兵指令仍在等待同步，请勿重复提交。");
    }
    const auto conditions = sentryIntervention();
    if (!conditions) {
        return QStringLiteral("请等待本席有效数据。");
    }
    if (const auto error = sentryBlockText(conditions->check(order)); !error.isEmpty()) {
        return error;
    }

    // §5.7.2 本机两次切换请求也至少间隔 5 秒。官方冷却从生效算，须由指挥手另核。
    using Policy = domain::SentryIntervention;
    if (Policy::switchesPosture(order.commandId) && sentryPostureRequestCoolingDown()) {
        return QStringLiteral("距本机上次姿态请求不足 %1 秒。").arg(Policy::postureCooldownSeconds);
    }

    return {};
}

QString ClientSession::sendSentryControl(quint64 generation, const domain::SentryOrder &order)
{
    if (const auto error = checkSentryControl(generation, order); !error.isEmpty()) {
        return error;
    }

    const auto packet = protocol::encodeSentryCtrlCommand(order.commandId);
    const auto error = submitCommand(domain::Operation::SentryControl, packet, order.commandId);
    if (domain::SentryIntervention::switchesPosture(order.commandId) && error.isEmpty()) {
        lastPostureRequest_ = CommandClock::now();
    }
    return error;
}

void ClientSession::observeSentryResult(const domain::SentryCtrlResult &result, qint64 receivedAtMs)
{
    // 缺码结果仍保留在接收历史中，不能提前解锁本机同号请求。
    if (!result.command_id || !result.result_code) {
        return;
    }
    const auto outcome = *result.result_code == 0 ? QStringLiteral("成功") : QStringLiteral("失败");
    const auto detail = QStringLiteral("收到同号指令 %1，结果码 %2（%3），归属待核。")
        .arg(*result.command_id).arg(*result.result_code).arg(outcome);
    observeCommand(domain::Operation::SentryControl, receivedAtMs, detail,
                   *result.command_id, *result.result_code);
}

} // namespace rm27::application
