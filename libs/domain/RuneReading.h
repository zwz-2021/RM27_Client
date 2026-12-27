#pragma once

#include "BasicData.h"

namespace rm27::domain {

enum class RuneStatus { Missing, Inactive, Activating, Activated, Unknown };
enum class RunePhase { Unknown, OutsideMatch, Small, Large, Invalidated };
enum class RuneArms { Missing, InRange, OutOfRange };
enum class RuneAverage { Missing, NotApplicable, Unexpected, Unconfirmed, Zero, OutOfRange, Valid };

// §2.2.27 不带大小、局号或时间。调用方传入同一身份、同局的新鲜上下文，缺失或过期传空。
// 只复制本次原始值与判读所需的时钟信息。更新时由调用方保证串行访问。
class RuneReading {
public:
    RuneReading(const RuneStatusSync &raw, const GameData *game, const RuneReading *previous = nullptr);

    const RuneStatusSync &raw() const
    {
        return raw_;
    }

    RuneStatus status() const;

    RunePhase phase() const
    {
        return phase_;
    }

    RuneArms armsState() const
    {
        return arms_;
    }

    // 仅在正在激活且大小可确认时返回类型。小机关和大小待定均无可用平均环数。
    std::optional<RuneSize> activatingSize() const;
    RuneAverage averageState() const;
    std::optional<float> validAverage() const;

    // 后到的时钟只能撤销判读依据，不能给旧包补发成绩。原始值和收包时的灯臂检查仍可查询。
    void observeGame(const GameData *game);

private:
    bool continues(const GameData &game) const;
    void rememberClock(const GameData &game);

    RuneStatusSync raw_;
    RunePhase phase_;
    RuneArms arms_;
    std::optional<std::uint32_t> round_;
    std::int32_t lastElapsedSeconds_ = 0;
    bool largeConfirmed_ = false;
};

} // namespace rm27::domain
