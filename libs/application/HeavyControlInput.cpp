#include "HeavyControlInput.h"
#include "ClientSession.h"
#include "domain/CustomControl.h"

#include <utility>

namespace rm27::application {

void HeavyControlInput::clear()
{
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
    if (focused_ && enabled_ && available_ && (!focusProbe_ || focusProbe_())
        && session_.heavyControlState() == HeavyControlState::MatchInProgress)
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
        pending_.reset();
        return false;
    }
    // A device can reuse its raw backing storage immediately after delivery.
    pending_.emplace(bytes.constData(), bytes.size());
    return true;
}

std::optional<QByteArray> HeavyControlInput::take()
{
    if (!revalidate()) return std::nullopt;
    return std::exchange(pending_, std::nullopt);
}

} // namespace rm27::application
