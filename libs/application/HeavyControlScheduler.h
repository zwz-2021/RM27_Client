#pragma once

#include "HeavyControlWriteClock.h"

#include <QByteArray>

#include <functional>
#include <memory>
#include <optional>

namespace rm27::application {

class HeavyControlWake;

// 仅在会话线程调用。样本归输入对象持有，调度器只在间隔满足后取最新一份，最多安排一次唤醒。
class HeavyControlScheduler final {
public:
    using Clock = HeavyControlWriteClock::Clock;
    using Now = std::function<Clock::time_point()>;
    using Take = std::function<std::optional<QByteArray>()>;
    using Receiver = std::function<void(QByteArray)>;

    explicit HeavyControlScheduler(Take take, Now now = Clock::now);
    ~HeavyControlScheduler();

    // 更换同步接收端会取消旧请求，保留上次交付或实际写出中较晚的时间。
    void setReceiver(Receiver receiver, std::shared_ptr<const HeavyControlWriteClock> writes = {});

    bool hasReceiver() const
    {
        return static_cast<bool>(receiver_);
    }

    // 回调内收到的新请求留到下一次事件。取消只撤销本地调度，不撤回已交接的字节。
    void request();
    void cancel();

private:
    void observeWrites();
    bool waitForInterval();
    void deliverLatest();

    std::shared_ptr<Take> take_;
    std::shared_ptr<const HeavyControlWriteClock> writes_;
    Now now_;
    std::shared_ptr<Receiver> receiver_;
    std::optional<Clock::time_point> lastCompletion_;
    std::unique_ptr<HeavyControlWake> wake_;
    bool delivering_ = false;
    bool cancelled_ = false;
    bool requestedAgain_ = false;
};

} // namespace rm27::application
