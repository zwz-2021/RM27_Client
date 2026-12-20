#pragma once

#include <QByteArray>
#include <chrono>
#include <functional>
#include <memory>
#include <optional>

namespace rm27::application {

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
    void setReceiver(Receiver receiver);
    bool hasReceiver() const { return bool(receiver_); }
    void request();
    void cancel();

private:
    class Wake;

    std::shared_ptr<Take> take_;
    Now now_;
    std::shared_ptr<Receiver> receiver_;
    std::optional<Clock::time_point> lastCompletion_;
    std::unique_ptr<Wake> wake_;
    bool delivering_ = false;
    bool cancelled_ = false;
    bool requestedAgain_ = false;
};

} // namespace rm27::application
