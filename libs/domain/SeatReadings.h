#pragma once

#include "BasicData.h"
#include "BasicSample.h"
#include "PathGeometry.h"
#include "RobotIdentity.h"

#include <array>

namespace rm27::domain {

struct PositionReading {
    // 只记录拒绝原因，收到其他机器人的坐标不能刷新本机读数。
    enum class Rejection { None, MissingOwner, UnknownOwner, OtherRobot, NonFinite };
    BasicSample<RobotPosition> sample;
    Rejection rejection = Rejection::None;
    std::optional<std::uint32_t> rejectedOwner;

    // 只替换归属匹配且坐标有限的样本。拒绝时保留上次有效值和收到时间，另记原因。
    void update(const RobotPosition &report, std::uint32_t expectedId, std::int64_t receivedAtMs, bool stale)
    {
        if (!report.hasFiniteValues()) {
            rejection = Rejection::NonFinite;
        } else if (!report.robot_id) {
            rejection = Rejection::MissingOwner;
        } else if (!identifyRobot(*report.robot_id)) {
            rejection = Rejection::UnknownOwner;
        } else if (*report.robot_id != expectedId) {
            rejection = Rejection::OtherRobot;
        } else {
            rejection = Rejection::None;
            rejectedOwner.reset();
            sample = {report, stale, receivedAtMs};
            return;
        }
        rejectedOwner = report.robot_id;
    }

    bool clear()
    {
        if (!sample.value && rejection == Rejection::None) {
            return false;
        }
        *this = {};
        return true;
    }
};

// 规划路径仅代表一次上报。几何结果或错误原因必须与本次原始报文配对。
struct PathReading {
    RobotPathPlanInfo raw;
    std::variant<PathGeometry, PathProblem> geometry;
};

struct BuffReading {
    BasicSample<Buff> sample;
    // 只对正时长估算倒计时，零表示已倒完。原始报文不随倒计时改变。
    std::optional<std::uint32_t> remainingSeconds;
};

struct BuffReadings {
    // §2.2.14 以类型 1 为首项。未知或缺失的类型共用一个诊断槽，避免无限增长。
    static constexpr std::size_t typeCount = 7;
    static constexpr std::size_t exchangeType = 6;
    std::array<BuffReading, typeCount> byType{};
    BuffReading other;

    BuffReading &forType(std::optional<std::uint32_t> type)
    {
        if (type && *type >= 1 && *type <= byType.size()) {
            return byType[*type - 1];
        }
        return other;
    }

    // 主题诊断取接收时间最新的一条，各类型仍独立过期。
    const BasicSample<Buff> &latest() const
    {
        const auto *result = &other.sample;
        for (const auto &reading : byType) {
            const auto &sample = reading.sample;
            if (sample.value && (!result->value || sample.receivedAtMs > result->receivedAtMs)) {
                result = &sample;
            }
        }
        return *result;
    }

    bool clear()
    {
        if (!latest().value) {
            return false;
        }
        *this = {};
        return true;
    }
};

// §2.2.32 指令类型无法唯一标识请求。count 统计收到的报文数，不能推断执行次数。
struct SentryResultReadings {
    BasicSample<SentryCtrlResult> latest;
    std::deque<SentryCtrlResult> history;
    std::uint64_t count = 0;

    void append(const SentryCtrlResult &report, std::int64_t receivedAtMs)
    {
        detail::appendRecent(history, report);
        latest = {report, false, receivedAtMs};
        ++count;
    }

    bool clear()
    {
        if (!latest.clear()) {
            return false;
        }
        history.clear();
        count = 0;
        return true;
    }
};

} // namespace rm27::domain
