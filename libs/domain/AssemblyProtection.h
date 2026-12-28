#pragma once

#include "MatchClock.h"

#include <algorithm>
#include <cstdint>
#include <optional>

namespace rm27::domain {

// 规则 §5.6.4.7。与四级装配总窗独立，使用扣除暂停后的本局比赛毫秒。
inline constexpr std::int64_t assemblyProtectionLimitMs = 45'000;

struct AssemblyObservation {
    std::int64_t elapsedMs;
    // 0 仅表示已核实本局还未成功。不能把未上报或原始 tech_level=0 当作这一事实。
    unsigned highestSuccess;
    bool assembling;
    bool zoneActive;

    constexpr bool valid() const
    {
        return elapsedMs >= 0 && elapsedMs <= matchDurationSeconds * 1000LL
            && highestSuccess <= maxAssemblyDifficulty;
    }

    constexpr bool countsTowardsLimit() const
    {
        return assembling && zoneActive;
    }
};

enum class ProtectionUpdate { Accepted, InvalidObservation, EarlierTime, LowerHighestSuccess };

// 只计入连续、已核实的区间。发生缺报或裁判更正时由调用方丢弃本值，按新依据恢复。
class AssemblyProtection {
public:
    // 已用量来自同一局的确认记录。缺少恢复依据时保留空值，不能默认赠送 45 秒。
    static constexpr std::optional<AssemblyProtection> restore(AssemblyObservation at, std::int64_t usedMs)
    {
        if (!at.valid() || usedMs < 0 || usedMs > assemblyProtectionLimitMs || usedMs > at.elapsedMs) {
            return std::nullopt;
        }
        return AssemblyProtection(at, usedMs);
    }

    // 调用者按生效顺序提交每次变化。新状态从本次时刻起生效，失败不改原记录。
    constexpr ProtectionUpdate record(AssemblyObservation next)
    {
        if (!next.valid()) {
            return ProtectionUpdate::InvalidObservation;
        }
        if (next.elapsedMs < last_.elapsedMs) {
            return ProtectionUpdate::EarlierTime;
        }
        if (next.highestSuccess < last_.highestSuccess) {
            return ProtectionUpdate::LowerHighestSuccess;
        }
        if (next.highestSuccess > last_.highestSuccess) {
            usedMs_ = 0;
        } else if (last_.countsTowardsLimit()) {
            // 离区、取消、同级再次成功都不刷新额度。
            usedMs_ = std::min(assemblyProtectionLimitMs, usedMs_ + next.elapsedMs - last_.elapsedMs);
        }
        last_ = next;
        return ProtectionUpdate::Accepted;
    }

    constexpr AssemblyObservation lastObservation() const
    {
        return last_;
    }

    constexpr std::int64_t usedMs() const
    {
        return usedMs_;
    }

    // 仅表示截至最后一次记录的余额，不能据此认定当前无敌或发射机构已经断电。
    constexpr std::int64_t remainingMs() const
    {
        return assemblyProtectionLimitMs - usedMs_;
    }

private:
    constexpr AssemblyProtection(AssemblyObservation at, std::int64_t usedMs)
        : last_(at), usedMs_(usedMs)
    {
    }

    AssemblyObservation last_;
    std::int64_t usedMs_;
};

} // namespace rm27::domain
