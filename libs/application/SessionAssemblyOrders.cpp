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

} // namespace

std::optional<domain::AssemblyRequest> ClientSession::lastAssemblyRequest() const
{
    return confirmedReadTimeMs() ? lastAssembly_ : std::nullopt;
}

QString ClientSession::assemblyPrerequisiteError(quint64 generation, quint64 previousRequestId) const
{
    constexpr auto action = domain::Operation::Assembly;
    if (const auto error = commandPrerequisiteError(action, generation); !error.isEmpty()) {
        return error;
    }
    const auto previous = commandStatus(action);
    if (previous.requestId != previousRequestId) {
        return QStringLiteral("装配请求已变化，请重新核对。");
    }
    if (previous.delivery == CommandDelivery::Submitted || previous.observation == CommandObservation::Waiting) {
        return QStringLiteral("上次装配请求仍在等待反馈，请勿重复提交。");
    }
    if (!staticFromCurrentRound_ || !basicState_.robotStatic.value->activeOnField()) {
        return QStringLiteral("请等待本局重装在线、在场且存活的身份同步。");
    }
    return {};
}

QString ClientSession::checkAssemblyStart(quint64 generation, quint64 previousRequestId,
                                          const domain::AssemblyStart &order) const
{
    if (const auto error = assemblyPrerequisiteError(generation, previousRequestId); !error.isEmpty()) {
        return error;
    }
    const auto progress = assemblyProgress();
    if (!progress) {
        return QStringLiteral("请等待本席装配数据。");
    }
    const auto *core = freshSample(basicState_.techCoreMotionState, receiveClock_.elapsed(), slowSampleMs);
    return startError(domain::assemblyStartBlock(order, *progress, core));
}

QString ClientSession::startAssembly(quint64 generation, quint64 previousRequestId, const domain::AssemblyStart &order)
{
    if (const auto error = checkAssemblyStart(generation, previousRequestId, order); !error.isEmpty()) {
        return error;
    }
    return submitAssembly({domain::AssemblyAction::Start, order.difficulty});
}

QString ClientSession::submitAssembly(domain::AssemblyRequest request)
{
    const domain::AssemblyCommand command{static_cast<quint32>(request.action), request.difficulty};
    const auto error = submitCommand(domain::Operation::Assembly, protocol::encodeAssemblyCommand(command));
    if (error.isEmpty()) {
        lastAssembly_ = request;
    }
    return error;
}

} // namespace rm27::application
