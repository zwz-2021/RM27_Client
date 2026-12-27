#pragma once

#include "domain/BasicState.h"

#include <QtGlobal>

namespace rm27::application {

// 本地时效按收包时刻算，和协议的发布频率分开。对局、动态、字节块 1 秒，其余周期数据 3 秒。
inline constexpr qint64 fastSampleMs = 1000;
inline constexpr qint64 slowSampleMs = 3000;

// 所有时间均为会话单调时钟毫秒。刚好到期即不可用，排队时间也计入样本年龄。
inline bool sampleExpired(qint64 receivedAtMs, qint64 nowMs, qint64 timeoutMs)
{
    return receivedAtMs <= nowMs - timeoutMs;
}

template<class T>
bool sampleExpired(const domain::BasicSample<T> &sample, qint64 nowMs, qint64 timeoutMs)
{
    return sample.value && sampleExpired(sample.receivedAtMs, nowMs, timeoutMs);
}

// 只更新标记，返回本轮是否发生变化。触发消息不参与这项定时检查。
template<class T>
bool refreshAge(domain::BasicSample<T> &sample, qint64 nowMs, qint64 timeoutMs)
{
    const bool stale = sampleExpired(sample, nowMs, timeoutMs);
    if (sample.stale == stale) {
        return false;
    }
    sample.stale = stale;
    return true;
}

// 会话线程临时借用，下一次写入或清理后失效。定时器未执行时，业务查询仍复核到达时间。
template<class T>
const T *freshSample(const domain::BasicSample<T> &sample, qint64 nowMs, qint64 timeoutMs)
{
    if (!sample.value || sample.stale || sampleExpired(sample, nowMs, timeoutMs)) {
        return nullptr;
    }
    return &*sample.value;
}

inline bool freshIdentity(const domain::BasicSample<domain::RobotStaticData> &identity,
                          int robotId, qint64 nowMs)
{
    const auto *robot = freshSample(identity, nowMs, slowSampleMs);
    return robot && robot->robot_id == static_cast<std::uint32_t>(robotId);
}

inline const domain::GameData *freshGame(const domain::BasicState &state, qint64 nowMs)
{
    return freshSample(state.game, nowMs, fastSampleMs);
}

// 接收新包和定时刷新共用。返回值表示读数、阶段或剩余时间有变化，供会话合并通知。
bool refreshRune(domain::BasicState &state, qint64 nowMs);
bool refreshBuff(domain::BuffReading &reading, qint64 nowMs);
bool refreshSeatReadings(domain::BasicState &state, qint64 nowMs);

} // namespace rm27::application
