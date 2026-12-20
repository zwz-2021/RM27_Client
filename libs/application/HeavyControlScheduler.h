#pragma once

#include <QByteArray>
#include <chrono>
#include <functional>
#include <memory>
#include <mutex>
#include <optional>

namespace rm27::application {

// A transport can finish writing after the synchronous receiver returns.
// Share only the last completion time, never payloads or a Qt object.
class HeavyControlWriteClock final {
public:
    using Clock = std::chrono::steady_clock;
    void record(Clock::time_point at);
    std::optional<Clock::time_point> last() const;
    bool ready(Clock::time_point now) const;

private:
    mutable std::mutex mutex_;
    std::optional<Clock::time_point> last_;
};

// Runs on the session thread. Only the input owns bytes. At most one wake-up
// is armed and every attempt pulls from the source after the rate check.
class HeavyControlScheduler final {
public:
    using Clock = std::chrono::steady_clock;
    using Now = std::function<Clock::time_point()>;
    using Take = std::function<std::optional<QByteArray>()>;
    using Receiver = std::function<void(QByteArray)>;

    explicit HeavyControlScheduler(Take take, Now now = Clock::now);
    ~HeavyControlScheduler();
    void setReceiver(Receiver receiver, std::shared_ptr<const HeavyControlWriteClock> writes = {});
    bool hasReceiver() const { return bool(receiver_); }
    void request();
    void cancel();

private:
    class Wake;

    std::shared_ptr<Take> take_;
    std::shared_ptr<const HeavyControlWriteClock> writes_;
    Now now_;
    std::shared_ptr<Receiver> receiver_;
    std::optional<Clock::time_point> lastCompletion_;
    std::unique_ptr<Wake> wake_;
    bool delivering_ = false;
    bool cancelled_ = false;
    bool requestedAgain_ = false;
};

} // namespace rm27::application
