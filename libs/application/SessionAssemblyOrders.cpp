#include "ClientSession.h"

#include "protocol/BasicCodec.h"

namespace rm27::application {
namespace {

QString startError(domain::AssemblyStartBlock block)
{
    using Block = domain::AssemblyStartBlock;
    switch (block) {
    case Block::None: return {};
    case Block::InvalidDifficulty: return QStringLiteral("请选择 1～4 级装配难度。");
    case Block::NoClock: return QStringLiteral("等待有效的比赛已用时间。");
    case Block::TooEarly: return QStringLiteral("尚未到达该难度的解锁时间。");
    case Block::MissingHistory: return QStringLiteral("请等待本局后勤同步有效的最高成功难度。");
    case Block::NeedsPrevious: return QStringLiteral("需先完成上一级装配。");
    case Block::AlreadyCompleted: return QStringLiteral("本局已完成四级装配，不能再次选择。");
    case Block::MissingCore: return QStringLiteral("等待科技核心同步可选上限、位置和放入状态。");
    case Block::AboveMaximum: return QStringLiteral("已超过科技核心报告的可选难度。");
    case Block::UnitInserted: return QStringLiteral("核心内已有能量单元，不能更改难度。");
    case Block::Moving: return QStringLiteral("科技核心运动中，请等待到位。");
    case Block::OpponentBusy: return QStringLiteral("对方正在装配，不能选择四级。");
    case Block::OpponentLevelFour: return QStringLiteral("对方正在装配四级，暂不能开始装配。");
    case Block::VerifyOpponent: return QStringLiteral("请现场核实对方装配状态允许选择此档。");
    case Block::VerifyZone: return QStringLiteral("请确认已激活装配区增益点。");
    }
    return QStringLiteral("无法核实装配条件。");
}

QString confirmationError(domain::AssemblyConfirmBlock block)
{
    using Block = domain::AssemblyConfirmBlock;
    switch (block) {
    case Block::None: return {};
    case Block::InvalidDifficulty: return QStringLiteral("请核实本次装配难度 1～4 级。");
    case Block::NotInPosition: return QStringLiteral("尚未同步科技核心到位。");
    case Block::NoUnit: return QStringLiteral("尚未同步能量单元已放入。");
    case Block::NoTranslation: return QStringLiteral("尚未同步平移完成。");
    case Block::NoRotation: return QStringLiteral("尚未同步旋转完成。");
    case Block::VerifyConditions: return QStringLiteral("请核实本次难度、所需步骤和装配区检卡状态。");
    case Block::TotalWindow: return QStringLiteral("四级总剩余时间已为零或超出 45 秒，请核实。");
    case Block::StepWindow: return QStringLiteral("四级步骤间隔读数超出 5 秒，请核实。");
    case Block::VerifyCooperation: return QStringLiteral("请核实双核心总窗与各步骤的协作时限。");
    case Block::VerifyFailure: return QStringLiteral("已提交确认，禁止继续干预。仅确认失败后可核实失败时刻重试。");
    case Block::RetryTooSoon: return QStringLiteral("确认失败后需等待 1 秒。");
    }
    return QStringLiteral("无法核实装配确认条件。");
}

QString cancellationError(domain::AssemblyCancelBlock block)
{
    using Block = domain::AssemblyCancelBlock;
    switch (block) {
    case Block::None: return {};
    case Block::NoActiveCore: return QStringLiteral("请等待当前装配的核心运动或到位状态。");
    case Block::NotVerified: return QStringLiteral("请核实本次难度、仍需取消且现场允许回收。");
    case Block::CheckLife: return QStringLiteral("当前同步为存活，请清除战亡时刻并重新核对。");
    case Block::NeedDeathTime: return QStringLiteral("请按本局比赛时钟填写实际战亡时刻（已用毫秒）。");
    case Block::WithdrawalExpired: return QStringLiteral("战亡已满 15 秒，请核对核心自动回收情况。");
    }
    return QStringLiteral("无法核实装配取消条件。");
}

} // namespace

QString ClientSession::assemblyLevelRestriction(unsigned level, const AssemblyProgress &progress,
                                                const domain::TechCoreMotionStateSync *core)
{
    using Block = domain::AssemblyStartBlock;
    const auto block = domain::assemblyStartBlock({level}, progress, core);
    // 操作手可先选档，再核实区域和对方状态。这里不代填任何一项核实结果。
    return block == Block::VerifyOpponent || block == Block::VerifyZone ? QString{} : startError(block);
}

std::optional<domain::AssemblyRequest> ClientSession::lastAssemblyRequest() const
{
    return confirmedReadTimeMs() ? lastAssembly_ : std::nullopt;
}

QString ClientSession::assemblyPrerequisiteError(quint64 generation, quint64 previousRequestId,
                                                 domain::AssemblyAction operation) const
{
    using Action = domain::AssemblyAction;
    constexpr auto action = domain::Operation::Assembly;
    if (const auto error = commandPrerequisiteError(action, generation); !error.isEmpty()) {
        return error;
    }
    const auto previous = commandStatus(action);
    if (previous.requestId != previousRequestId) {
        return QStringLiteral("装配请求已变化，请重新核对。");
    }
    const auto &robot = *basicState_.robotStatic.value;
    const bool withdrawal = operation == Action::Cancel && robot.reportsDeath();
    if (!staticFromCurrentRound_ || (!robot.reportsAlive() && !withdrawal)
        || domain::resourceBlock(freshGameForIdentity(), robot) != domain::ResourceBlock::None) {
        return QStringLiteral("请核对本局重装在线、在场和存活状态。战亡时仅允许核实后取消。");
    }
    if (operation != Action::Start && lastAssembly_ && lastAssembly_->action == Action::Cancel) {
        return QStringLiteral("本次已提交取消，请核实回收结果，不能继续确认或重复取消。");
    }
    // 战亡后仍需手动取消。允许结束上笔业务等待，但不能抢占未结束的 MQTT 写入。
    if (previous.delivery == CommandDelivery::Submitted
        || (!withdrawal && previous.observation == CommandObservation::Waiting)) {
        return QStringLiteral("上次装配请求仍在等待反馈，请勿重复提交。");
    }
    if (operation == Action::Cancel && lastAssemblyConfirmMs_ && !withdrawal) {
        return QStringLiteral("已确认装配，请勿干预，等待核心回收。");
    }
    return {};
}

QString ClientSession::checkAssemblyStart(quint64 generation, quint64 previousRequestId,
                                          const domain::AssemblyStart &order) const
{
    const auto error = assemblyPrerequisiteError(generation, previousRequestId, domain::AssemblyAction::Start);
    if (!error.isEmpty()) {
        return error;
    }
    const auto progress = assemblyProgress();
    if (!progress) {
        return QStringLiteral("请等待本席装配数据。");
    }
    const auto *core = freshSample(basicState_.techCoreMotionState, receiveClock_.elapsed(), slowSampleMs);
    const bool awaitingReturn = lastAssembly_ && lastAssembly_->action != domain::AssemblyAction::Start;
    if (awaitingReturn && (!core || core->position() != domain::TechCorePosition::Initial)) {
        return QStringLiteral("已提交确认或取消，请勿干预，等待核心回到初始位置。");
    }
    return startError(domain::assemblyStartBlock(order, *progress, core));
}

QString ClientSession::startAssembly(quint64 generation, quint64 previousRequestId, const domain::AssemblyStart &order)
{
    if (const auto error = checkAssemblyStart(generation, previousRequestId, order); !error.isEmpty()) {
        return error;
    }
    return submitAssembly({domain::AssemblyAction::Start, order.difficulty});
}

QString ClientSession::assemblyDifficultyError(unsigned difficulty) const
{
    if (!domain::validAssemblyDifficulty(difficulty)) {
        return QStringLiteral("请核实本次装配难度 1～4 级。");
    }
    if (lastAssembly_ && lastAssembly_->difficulty != difficulty) {
        return QStringLiteral("与本次请求的装配难度不符，请重新核对。");
    }
    return {};
}

QString ClientSession::checkAssemblyConfirmation(quint64 generation, quint64 previousRequestId,
                                                 const domain::AssemblyConfirmation &order) const
{
    const auto prerequisite = assemblyPrerequisiteError(generation, previousRequestId, domain::AssemblyAction::Confirm);
    if (!prerequisite.isEmpty()) {
        return prerequisite;
    }
    if (const auto error = assemblyDifficultyError(order.difficulty); !error.isEmpty()) {
        return error;
    }
    const auto *game = freshGameForIdentity();
    const auto elapsedMs = domain::matchElapsedMs(game);
    const auto &sample = basicState_.techCoreMotionState;
    const auto *core = freshSample(sample, receiveClock_.elapsed(), slowSampleMs);
    const auto previous = commandStatus(domain::Operation::Assembly);
    if (!elapsedMs || !core || (previousRequestId && sample.receivedAtMs <= previous.submittedAtMs)) {
        return QStringLiteral("请等待本次装配的科技核心状态和比赛时间。");
    }
    if (order.difficulty > domain::assemblyDifficultyTimeLimit(game).value_or(0)) {
        return QStringLiteral("本次核实的难度尚未按比赛时间解锁。");
    }
    return confirmationError(domain::assemblyConfirmBlock(order, *core, *elapsedMs, lastAssemblyConfirmMs_));
}

QString ClientSession::confirmAssembly(quint64 generation, quint64 previousRequestId,
                                       const domain::AssemblyConfirmation &order)
{
    const auto error = checkAssemblyConfirmation(generation, previousRequestId, order);
    if (!error.isEmpty()) {
        return error;
    }
    return submitAssembly({domain::AssemblyAction::Confirm, order.difficulty});
}

QString ClientSession::checkAssemblyCancellation(quint64 generation, quint64 previousRequestId,
                                                 const domain::AssemblyCancellation &order) const
{
    const auto prerequisite = assemblyPrerequisiteError(generation, previousRequestId, domain::AssemblyAction::Cancel);
    if (!prerequisite.isEmpty()) {
        return prerequisite;
    }
    if (const auto error = assemblyDifficultyError(order.difficulty); !error.isEmpty()) {
        return error;
    }
    const auto *core = freshSample(basicState_.techCoreMotionState, receiveClock_.elapsed(), slowSampleMs);
    const bool dead = basicState_.robotStatic.value->reportsDeath();
    return cancellationError(domain::assemblyCancelBlock(order, dead, core, freshGameForIdentity()));
}

QString ClientSession::cancelAssembly(quint64 generation, quint64 previousRequestId,
                                      const domain::AssemblyCancellation &order)
{
    const auto error = checkAssemblyCancellation(generation, previousRequestId, order);
    if (!error.isEmpty()) {
        return error;
    }
    return submitAssembly({domain::AssemblyAction::Cancel, order.difficulty});
}

void ClientSession::observeAssemblyCore(const domain::TechCoreMotionStateSync &core, qint64 receivedAtMs)
{
    if (!lastAssembly_) {
        return;
    }
    // 运动或到位允许操作手核实后继续，不能证明本机选档已生效。三项操作共用一个本地请求槽。
    constexpr auto action = domain::Operation::Assembly;
    if (lastAssembly_->action == domain::AssemblyAction::Start) {
        if (core.movingOrInPosition()) {
            observeCommand(action, receivedAtMs, QStringLiteral("已观察到核心运动或到位，请核实当前装配难度。"));
        }
    } else if (core.position() == domain::TechCorePosition::Initial && core.unitInserted() == false) {
        markResultUnknown(action, receivedAtMs, QStringLiteral("核心已回初始位置，未放入单元。本次结果未知。"));
    }
}

QString ClientSession::submitAssembly(domain::AssemblyRequest request)
{
    const domain::AssemblyCommand command{static_cast<quint32>(request.action), request.difficulty};
    const auto error = submitCommand(domain::Operation::Assembly, protocol::encodeAssemblyCommand(command));
    if (error.isEmpty()) {
        lastAssembly_ = request;
        lastAssemblyConfirmMs_.reset();
        const auto &game = basicState_.game.value;
        if (request.action == domain::AssemblyAction::Confirm && game) {
            lastAssemblyConfirmMs_ = domain::matchElapsedMs(&*game);
        }
    }
    return error;
}

} // namespace rm27::application
