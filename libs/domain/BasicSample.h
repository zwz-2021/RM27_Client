#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>
#include <optional>

namespace rm27::domain {

// 会话线程按值持有一条读数。过期时保留原值供诊断，清除时连同本地接收时间一起移除。
template<class T>
struct BasicSample {
    std::optional<T> value;
    bool stale = false;
    std::int64_t receivedAtMs = -1; // 本地单调时钟毫秒，-1 表示尚未收到。

    // 返回是否移除了已有读数，供调用方合并状态变更通知。
    bool clear()
    {
        if (!value) {
            return false;
        }
        *this = {};
        return true;
    }
};

namespace detail {

// 仅保留最近五条实收记录。事件和哨兵回报使用独立队列，不按内容去重。
template<class Report>
void appendRecent(std::deque<Report> &history, const Report &report)
{
    constexpr std::size_t historyLimit = 5;
    if (history.size() == historyLimit) {
        history.pop_front();
    }
    history.push_back(report);
}

} // namespace detail
} // namespace rm27::domain
