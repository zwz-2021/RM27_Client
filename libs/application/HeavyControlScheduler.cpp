#include "HeavyControlScheduler.h"

#include "HeavyControlWake.h"

#include <QPointer>

#include <algorithm>
#include <utility>

namespace rm27::application {

HeavyControlScheduler::HeavyControlScheduler(Take take, Now now)
    : take_(std::make_shared<Take>(std::move(take))), now_(std::move(now)),
      wake_(std::make_unique<HeavyControlWake>(*this))
{
}

HeavyControlScheduler::~HeavyControlScheduler() = default;

void HeavyControlScheduler::observeWrites()
{
    if (writes_) {
        lastCompletion_ = std::max(lastCompletion_, writes_->last());
    }
}

void HeavyControlScheduler::setReceiver(Receiver receiver, std::shared_ptr<const HeavyControlWriteClock> writes)
{
    cancel();
    observeWrites();
    writes_ = receiver ? std::move(writes) : nullptr;
    receiver_ = receiver ? std::make_shared<Receiver>(std::move(receiver)) : nullptr;
}

void HeavyControlScheduler::cancel()
{
    wake_->cancel();
    cancelled_ = true;
    requestedAgain_ = false;
}

bool HeavyControlScheduler::waitForInterval()
{
    // 上一次 QoS 0 写出可能晚于接收回调返回。未到时间就让输入对象继续保管最新样本。
    observeWrites();
    if (!lastCompletion_) {
        return false;
    }
    const auto delay = HeavyControlWriteClock::remaining(*lastCompletion_, now_());
    if (delay == std::chrono::nanoseconds::zero()) {
        return false;
    }
    wake_->arm(delay);
    return true;
}

void HeavyControlScheduler::request()
{
    if (!receiver_) {
        return;
    }
    if (delivering_) {
        requestedAgain_ = true;
        return;
    }
    if (!waitForInterval()) {
        deliverLatest();
    }
}

void HeavyControlScheduler::deliverLatest()
{
    wake_->cancel();
    // 取样和接收回调都可能销毁会话。唤醒对象与本调度器同寿命，回调返回先检查它。
    const QPointer<HeavyControlWake> alive(wake_.get());
    delivering_ = true;
    cancelled_ = false;
    const auto take = take_;
    auto sample = (*take)();
    if (!alive) {
        return;
    }

    // 接收端可能在回调里解绑，保留局部引用直到本次状态更新结束。
    const auto receiver = receiver_;
    const bool deliver = sample && !cancelled_;
    if (deliver) {
        (*receiver)(std::move(*sample));
        if (!alive) {
            return;
        }
        lastCompletion_ = now_();
    }
    delivering_ = false;
    if (std::exchange(requestedAgain_, false)) {
        wake_->arm(deliver ? HeavyControlWriteClock::minimumInterval : std::chrono::nanoseconds::zero());
    }
}

} // namespace rm27::application
