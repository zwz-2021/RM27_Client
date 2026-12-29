#include "HeavyControlInput.h"

#include "ClientSession.h"
#include "HeavyControlScheduler.h"
#include "domain/CustomControl.h"

#include <utility>

namespace rm27::application {

HeavyControlInput::HeavyControlInput(const ClientSession &session)
    : session_(session)
{
}

HeavyControlInput::~HeavyControlInput() = default;

void HeavyControlInput::setReceiver(std::function<void(QByteArray)> receiver,
                                    std::shared_ptr<const HeavyControlWriteClock> writes)
{
    clear();
    // 解绑、重连或重启会话时保留调度器记录的上次交付时间。
    if (!scheduler_ && receiver) {
        scheduler_ = std::make_unique<HeavyControlScheduler>([this] { return takePending(); });
    }
    if (scheduler_) {
        scheduler_->setReceiver(std::move(receiver), std::move(writes));
    }
}

bool HeavyControlInput::enableController(std::function<bool()> live)
{
    if (enabled_ || available_ || !live || !scheduler_ || !scheduler_->hasReceiver()) {
        return false;
    }
    enabled_ = available_ = true;
    controllerLive_ = std::move(live);
    return revalidate();
}

void HeavyControlInput::discardSample()
{
    ++generation_;
    if (scheduler_) {
        scheduler_->cancel();
    }
    collecting_.reset();
    pending_.reset();
}

void HeavyControlInput::clear()
{
    discardSample();
    if (controllerLive_) {
        controllerLive_ = {};
        enabled_ = available_ = false;
    }
}

void HeavyControlInput::setFocusProbe(std::function<bool()> hasFocus)
{
    clear();
    focusProbe_ = std::move(hasFocus);
}

void HeavyControlInput::updateCondition(bool &condition, bool satisfied)
{
    condition = satisfied;
    if (!satisfied) {
        clear();
    }
}

void HeavyControlInput::setFocused(bool focused)
{
    updateCondition(focused_, focused);
}

void HeavyControlInput::setEnabled(bool enabled)
{
    updateCondition(enabled_, enabled);
}

void HeavyControlInput::setSourceAvailable(bool available)
{
    updateCondition(available_, available);
}

bool HeavyControlInput::revalidate()
{
    // 焦点查询可能同步清空旧输入并收到新样本。代次改变后，旧调用不能再取走或清掉新值。
    const auto beforeProbe = generation_;
    const bool ready = focused_ && enabled_ && available_ && (!focusProbe_ || focusProbe_());
    if (beforeProbe != generation_) {
        return false;
    }
    // 取样时也检查串口线程是否已退出、最后一帧是否已过期，不能只依赖界面定时器。
    if (!ready || (controllerLive_ && !controllerLive_())
        || session_.heavyControlState() != HeavyControlState::MatchInProgress) {
        clear();
        return false;
    }
    return true;
}

std::optional<HeavyControlInput::Ticket> HeavyControlInput::beginSample()
{
    if (!revalidate()) {
        return std::nullopt;
    }
    collecting_ = Ticket{};
    return collecting_;
}

bool HeavyControlInput::submit(const Ticket &ticket, const QByteArray &bytes)
{
    if (!revalidate() || !collecting_ || collecting_->marker_ != ticket.marker_) {
        return false;
    }
    collecting_.reset();
    if (bytes.size() > domain::customControlMaxDataBytes) {
        clear();
        return false;
    }
    // 设备可能立即复用底层缓冲区。即使传入的是 fromRawData，也在此复制字节。
    pending_.emplace(bytes.constData(), bytes.size());
    if (scheduler_) {
        scheduler_->request();
    }
    return true;
}

std::optional<QByteArray> HeavyControlInput::take()
{
    if (scheduler_ && scheduler_->hasReceiver()) {
        return std::nullopt;
    }
    return takePending();
}

std::optional<QByteArray> HeavyControlInput::takePending()
{
    if (!revalidate()) {
        return std::nullopt;
    }
    return std::exchange(pending_, std::nullopt);
}

} // namespace rm27::application
