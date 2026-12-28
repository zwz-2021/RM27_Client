#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

enum class TechCorePosition : std::uint32_t { Initial = 1, Moving = 2, InPosition = 3 };

// §2.2.22 出现字段不等于该条件成立。两个剩余时间独立，按各自适用条件解释。
struct TechCoreMotionStateSync {
    std::optional<std::uint32_t> maximum_difficulty_level;
    std::optional<std::uint32_t> basic_state;
    std::optional<std::uint32_t> putin_state;
    std::optional<std::uint32_t> move_state;
    std::optional<std::uint32_t> rotate_state;
    std::optional<std::uint32_t> enemy_core_status;
    std::optional<std::uint32_t> remain_time_all;  // 四级装配总剩余秒数
    std::optional<std::uint32_t> remain_time_step; // 四级装配或战亡临时激活缓冲期的步骤剩余秒数

    // 保留原码供界面显示。业务层只接受协议已定义的位置和步骤标志。
    constexpr std::optional<TechCorePosition> position() const
    {
        if (!basic_state) {
            return std::nullopt;
        }
        const auto value = static_cast<TechCorePosition>(*basic_state);
        switch (value) {
        case TechCorePosition::Initial:
        case TechCorePosition::Moving:
        case TechCorePosition::InPosition:
            return value;
        }
        return std::nullopt;
    }

    constexpr bool movingOrInPosition() const
    {
        const auto current = position();
        return current == TechCorePosition::Moving || current == TechCorePosition::InPosition;
    }

    static constexpr std::optional<bool> stepReported(std::optional<std::uint32_t> code)
    {
        if (!code || *code > 1) {
            return std::nullopt;
        }
        return *code == 1;
    }

    constexpr std::optional<bool> unitInserted() const
    {
        return stepReported(putin_state);
    }
};

// §2.2.24 独立保留三项同步值，不能用单机静态状态补齐。
struct RobotPerformanceSelectionSync {
    std::optional<std::uint32_t> shooter;
    std::optional<std::uint32_t> chassis;
    std::optional<std::uint32_t> sentry_control;
};

// §2.2.27 同步报文不含机关大小、阵营与剩余机会。成绩是否适用由 RuneReading 判断。
struct RuneStatusSync {
    std::optional<std::uint32_t> rune_status;
    std::optional<std::uint32_t> activated_arms;
    std::optional<float> average_rings;
};

enum class SentryPosture : std::uint32_t { Attack = 1, Defense = 2, Movement = 3 };
enum class SentryStrength { Default, Powered, Weakened };

// §2.2.28 强化与弱化是两个独立值。未知编号保留在 posture_id，不能解释为默认姿态。
struct SentryStatusSync {
    std::optional<std::uint32_t> posture_id;
    std::optional<bool> is_weakened;
    std::optional<bool> is_powered;

    // 强弱标志缺失或同时为真时，原始值仍保留，但没有可套用的效果。
    std::optional<SentryStrength> strength() const
    {
        if (!is_weakened || !is_powered || (*is_weakened && *is_powered)) {
            return std::nullopt;
        }
        if (*is_weakened) {
            return SentryStrength::Weakened;
        }
        return *is_powered ? SentryStrength::Powered : SentryStrength::Default;
    }

    std::optional<SentryPosture> posture() const
    {
        if (!posture_id) {
            return std::nullopt;
        }
        const auto value = static_cast<SentryPosture>(*posture_id);
        switch (value) {
        case SentryPosture::Attack:
        case SentryPosture::Defense:
        case SentryPosture::Movement:
            return value;
        }
        return std::nullopt;
    }
};

// §2.2.30 目标和闸门状态保留原始编号。发射确认不在这条同步报文中。
struct DartSelectTargetStatusSync {
    std::optional<std::uint32_t> target_id;
    std::optional<std::uint32_t> open;
};

// §2.2.32 回报携带的是指令类型，不能当作唯一请求流水号。
struct SentryCtrlResult {
    std::optional<std::uint32_t> command_id;
    std::optional<std::uint32_t> result_code;
};

} // namespace rm27::domain
