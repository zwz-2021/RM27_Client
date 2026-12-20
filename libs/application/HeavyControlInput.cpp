#include "HeavyControlInput.h"
#include "HeavyControlScheduler.h"
#include "ClientSession.h"
#include "domain/CustomControl.h"

#include <utility>

namespace rm27::application {

HeavyControlInput::HeavyControlInput(const ClientSession &session) : session_(session) {}

HeavyControlInput::~HeavyControlInput() = default;

void HeavyControlInput::setReceiver(std::function<void(QByteArray)> receiver,
                                    std::shared_ptr<const HeavyControlWriteClock> writes)
{
    clear();
    // Keep the last delivery time across detach, reconnect and session restart.
    if (!scheduler_ && receiver)
        scheduler_ = std::make_unique<HeavyControlScheduler>([this] { return takePending(); });
    if (scheduler_) scheduler_->setReceiver(std::move(receiver), std::move(writes));
}

void HeavyControlInput::clear()
{
    ++generation_;
    if (scheduler_) scheduler_->cancel();
    collecting_.reset();
    pending_.reset();
}

void HeavyControlInput::setFocusProbe(std::function<bool()> hasFocus)
{
    clear();
    focusProbe_ = std::move(hasFocus);
}

void HeavyControlInput::setFocused(bool focused)
{
    focused_ = focused;
    if (!focused) clear();
}

void HeavyControlInput::setEnabled(bool enabled)
{
    enabled_ = enabled;
    if (!enabled) clear();
}

void HeavyControlInput::setSourceAvailable(bool available)
{
    available_ = available;
    if (!available) clear();
}

bool HeavyControlInput::revalidate()
{
    // A focus query can synchronously invalidate input and deliver a newer
    // sample. The earlier attempt must neither take nor clear that sample.
    const auto generation = generation_;
    const bool ready = focused_ && enabled_ && available_ && (!focusProbe_ || focusProbe_());
    if (generation != generation_) return false;
    if (ready && session_.heavyControlState() == HeavyControlState::MatchInProgress)
        return true;
    clear();
    return false;
}

std::optional<HeavyControlInput::Ticket> HeavyControlInput::beginSample()
{
    if (!revalidate()) return std::nullopt;
    collecting_ = Ticket{};
    return collecting_;
}

bool HeavyControlInput::submit(const Ticket &ticket, const QByteArray &bytes)
{
    if (!revalidate() || !collecting_ || collecting_->marker_ != ticket.marker_) return false;
    collecting_.reset();
    if (bytes.size() > domain::customControlMaxDataBytes) {
        clear();
        return false;
    }
    // A device can reuse its raw backing storage immediately after delivery.
    pending_.emplace(bytes.constData(), bytes.size());
    if (scheduler_) scheduler_->request();
    return true;
}

std::optional<QByteArray> HeavyControlInput::take()
{
    if (scheduler_ && scheduler_->hasReceiver()) return std::nullopt;
    return takePending();
}

std::optional<QByteArray> HeavyControlInput::takePending()
{
    if (!revalidate()) return std::nullopt;
    return std::exchange(pending_, std::nullopt);
}

} // namespace rm27::application
