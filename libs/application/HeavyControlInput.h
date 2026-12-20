#pragma once

#include <QByteArray>
#include <functional>
#include <memory>
#include <optional>

namespace rm27::application {

class ClientSession;

// Access on the session thread. A source must obtain a ticket at capture time,
// before any asynchronous delivery, and return that same ticket with the data.
class HeavyControlInput final {
public:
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
    std::optional<QByteArray> take();

private:
    friend class ClientSession;
    explicit HeavyControlInput(const ClientSession &session) : session_(session) {}
    HeavyControlInput(const HeavyControlInput &) = delete;
    HeavyControlInput &operator=(const HeavyControlInput &) = delete;

    void clear();
    bool revalidate();

    const ClientSession &session_;
    std::function<bool()> focusProbe_;
    bool focused_ = false;
    bool enabled_ = false;
    bool available_ = false;
    std::optional<Ticket> collecting_;
    std::optional<QByteArray> pending_;
};

} // namespace rm27::application
