#include "SampleFreshness.h"

#include "ClientSession.h"

namespace rm27::application {

bool refreshRune(domain::BasicState &state, qint64 nowMs)
{
    auto &sample = state.rune;
    if (!sample.value) {
        return false;
    }

    // 替换旧比赛时钟前也要检查。不能让一次延迟刷新把已经中断的能量机关阶段接起来。
    const auto previousPhase = sample.value->phase();
    const bool changed = refreshAge(sample, nowMs, slowSampleMs);
    sample.value->observeGame(sample.stale ? nullptr : freshGame(state, nowMs));
    return changed || sample.value->phase() != previousPhase;
}

bool refreshBuff(domain::BuffReading &reading, qint64 nowMs)
{
    auto &sample = reading.sample;
    if (!sample.value) {
        return false;
    }
    const bool changed = refreshAge(sample, nowMs, slowSampleMs);
    std::optional<std::uint32_t> remainingSeconds;
    const auto &report = sample.value;
    if (report->buff_left_time.value_or(0) > 0) {
        // 先比较截止时间再算整秒，避免极老的排队样本在做减法时溢出。
        constexpr qint64 msPerSecond = 1000;
        const auto durationSeconds = *report->buff_left_time;
        const auto durationMs = durationSeconds * msPerSecond;
        remainingSeconds = sampleExpired(sample, nowMs, durationMs)
            ? 0u
            : durationSeconds - static_cast<std::uint32_t>((nowMs - sample.receivedAtMs) / msPerSecond);
    }
    if (remainingSeconds == reading.remainingSeconds) {
        return changed;
    }
    reading.remainingSeconds = remainingSeconds;
    return true;
}

bool refreshSeatReadings(domain::BasicState &state, qint64 nowMs)
{
    // 每项都要处理，不能在第一项变化后短路。
    bool changed = refreshRune(state, nowMs);
    changed |= refreshAge(state.techCoreMotionState, nowMs, slowSampleMs);
    changed |= refreshAge(state.performanceSelection, nowMs, slowSampleMs);
    changed |= refreshAge(state.sentryPosition.sample, nowMs, slowSampleMs);
    changed |= refreshAge(state.sentryStatus, nowMs, slowSampleMs);
    changed |= refreshAge(state.dartStatus, nowMs, slowSampleMs);
    return changed;
}

void ClientSession::refreshFreshness()
{
    if (!active_) {
        return;
    }

    refreshPermissions();
    const auto generation = dataGeneration_;
    const auto nowMs = receiveClock_.elapsed();
    auto &state = basicState_;
    bool changed = refreshAge(state.game, nowMs, fastSampleMs);
    changed |= refreshAge(state.units, nowMs, slowSampleMs);
    changed |= refreshAge(state.logistics, nowMs, slowSampleMs);
    changed |= refreshAge(state.globalSpecialMechanism, nowMs, slowSampleMs);
    changed |= refreshAge(state.robotStatic, nowMs, slowSampleMs);

    // 重验焦点可能同步换连接，新会话使用自己的时钟。
    heavyControlInput_.revalidate();
    if (generation != dataGeneration_) {
        return;
    }

    changed |= refreshAge(state.robotDynamic, nowMs, fastSampleMs);
    changed |= refreshAge(state.robotModule, nowMs, slowSampleMs);
    changed |= refreshAge(state.robotInjury, nowMs, slowSampleMs);
    changed |= refreshAge(state.robotRespawn, nowMs, slowSampleMs);

    if (state.robotStatic.stale) {
        clearCommands();
        // 身份过期后，依赖归属的读数不能随下一次身份恢复而复用。
        changed |= state.clearSeatReadings();
        changed |= state.units.clear();
    } else {
        expireCommands(nowMs);
        changed |= refreshSeatReadings(state, nowMs);
        changed |= refreshAge(state.robotPosition.sample, nowMs, slowSampleMs);
        for (auto &reading : state.buffs.byType) {
            changed |= refreshBuff(reading, nowMs);
        }
        changed |= refreshBuff(state.buffs.other, nowMs);
    }
    auto &block = state.customByteBlock;
    bool blockChanged = false;
    if (block.value && !block.stale) {
        blockChanged = refreshAge(block, nowMs, fastSampleMs);
    }
    notifySampleChanges(generation, changed, blockChanged);
}

} // namespace rm27::application
