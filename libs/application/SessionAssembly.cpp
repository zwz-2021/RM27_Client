#include "ClientSession.h"

#include "domain/AssemblyProtection.h"

namespace rm27::application {
namespace {

QString observationError(domain::ProtectionUpdate result)
{
    switch (result) {
    case domain::ProtectionUpdate::Accepted:
        return {};
    case domain::ProtectionUpdate::InvalidObservation:
        return QStringLiteral("请核对比赛时刻与已成功的最高难度。");
    case domain::ProtectionUpdate::EarlierTime:
        return QStringLiteral("记录时刻早于上次核对，原记录保留。");
    case domain::ProtectionUpdate::LowerHighestSuccess:
        return QStringLiteral("最高成功难度回退。若为裁判更正，请清除后按已核实的累计值恢复。");
    }
    return QStringLiteral("装配记录无效。");
}

} // namespace

std::optional<domain::AssemblyProtection> ClientSession::assemblyProtection() const
{
    const auto *game = freshGameForIdentity();
    if (!domain::isHeavySeat(seat_, robotId_) || !game || !game->current_round.value_or(0)) {
        return std::nullopt;
    }
    return basicState_.assemblyProtection;
}

QString ClientSession::recordAssemblyProtection(quint64 generation, domain::AssemblyObservation at,
                                                std::optional<qint64> baselineUsedMs)
{
    if (!domain::isHeavySeat(seat_, robotId_) || !generation || generation != draftGeneration()) {
        return QStringLiteral("请在当前重装席重新核对记录。");
    }
    const auto *game = freshGameForIdentity();
    const auto elapsedSeconds = domain::matchElapsedSeconds(game);
    if (!elapsedSeconds || !game->current_round.value_or(0)) {
        return QStringLiteral("等待本局比赛阶段和时钟同步。");
    }
    // 秒级同步仅用于排除未来时刻，绝不以收包时间代替现场区间。
    if (!at.valid() || at.elapsedMs / 1000 > *elapsedSeconds) {
        return QStringLiteral("请核对最高成功难度和比赛时刻，不能超出当前已同步的秒数。");
    }

    auto &entry = basicState_.assemblyProtection;
    if (baselineUsedMs) {
        if (entry) {
            return QStringLiteral("本局已有核对记录。重新建立基准前请先清除旧记录。");
        }
        entry = domain::AssemblyProtection::restore(at, *baselineUsedMs);
        if (!entry) {
            return QStringLiteral("已用时间须在 0 到 %1 毫秒之间，且不得超过本局已用时间。")
                .arg(domain::assemblyProtectionLimitMs);
        }
    } else {
        if (!entry) {
            return QStringLiteral("请先提供本局已核实的累计值。");
        }
        const auto error = observationError(entry->record(at));
        if (!error.isEmpty()) {
            return error;
        }
    }
    emit basicStateChanged();
    return {};
}

QString ClientSession::clearAssemblyProtection(quint64 generation)
{
    if (!domain::isHeavySeat(seat_, robotId_) || !generation || generation != draftGeneration()) {
        return QStringLiteral("席位或操作上下文已变化，请重新核对。");
    }
    if (basicState_.assemblyProtection) {
        basicState_.assemblyProtection.reset();
        emit basicStateChanged();
    }
    return {};
}

} // namespace rm27::application
