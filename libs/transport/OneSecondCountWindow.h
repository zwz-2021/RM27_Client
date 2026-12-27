#pragma once

#include <QtTypes>
#include <deque>

namespace rm27::transport {

// 在接收线程按单调毫秒合并计数。record 计入本次事件，countAt 只清理过期项。
// 两者均返回 (nowMs - 1000, nowMs] 内的事件总数，换会话先 clear。
class OneSecondCountWindow {
public:
    quint64 record(qint64 nowMs)
    {
        countAt(nowMs);
        if (buckets_.empty() || buckets_.back().timeMs != nowMs) {
            buckets_.push_back({nowMs, 0});
        }
        ++buckets_.back().count;
        return ++count_;
    }

    quint64 countAt(qint64 nowMs)
    {
        while (!buckets_.empty() && nowMs - buckets_.front().timeMs >= windowMs) {
            count_ -= buckets_.front().count;
            buckets_.pop_front();
        }
        return count_;
    }

    void clear()
    {
        buckets_.clear();
        count_ = 0;
    }

private:
    static constexpr qint64 windowMs = 1000;

    struct Bucket {
        qint64 timeMs;
        quint64 count;
    };
    std::deque<Bucket> buckets_;
    quint64 count_ = 0;
};

} // namespace rm27::transport
