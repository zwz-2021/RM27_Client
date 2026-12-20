#pragma once

#include <QByteArray>
#include <functional>
#include <memory>
#include <optional>

namespace rm27::application {

class ClientSession;
class HeavyControlScheduler;
class HeavyControlWriteClock;

// Access on the session thread. A source must obtain a ticket at capture time,
// before any asynchronous delivery, and return that same ticket with the data.
class HeavyControlInput final {
public:
    ~HeavyControlInput();

    class Ticket {
        friend class HeavyControlInput;
        Ticket() = default;
        // The handle is unique across sources and session lifetimes, including
        // a new session constructed at a previous object's address.
        struct Marker {};
        std::shared_ptr<const Marker> marker_ = std::make_shared<Marker>();
    };

    // The window binding also provides a synchronous check for slots that run
    // before the Qt focus-change notification reaches us.
    void setFocusProbe(std::function<bool()> hasFocus);
    void setFocused(bool focused);
    void setEnabled(bool enabled);
    void setSourceAvailable(bool available);
    std::optional<Ticket> beginSample();
    bool submit(const Ticket &ticket, const QByteArray &bytes);
    // Binding or replacing a synchronous receiver invalidates older captures.
    // With a receiver, only the scheduler can consume a submitted sample.
    void setReceiver(std::function<void(QByteArray)> receiver,
                     std::shared_ptr<const HeavyControlWriteClock> writes = {});
    std::optional<QByteArray> take();

private:
    friend class ClientSession;
    explicit HeavyControlInput(const ClientSession &session);
    HeavyControlInput(const HeavyControlInput &) = delete;
    HeavyControlInput &operator=(const HeavyControlInput &) = delete;

    void clear();
    bool revalidate();
    std::optional<QByteArray> takePending();

    const ClientSession &session_;
    std::function<bool()> focusProbe_;
    bool focused_ = false;
    bool enabled_ = false;
    bool available_ = false;
    quint64 generation_ = 0;
    std::optional<Ticket> collecting_;
    std::optional<QByteArray> pending_;
    std::unique_ptr<HeavyControlScheduler> scheduler_;
};

} // namespace rm27::application
