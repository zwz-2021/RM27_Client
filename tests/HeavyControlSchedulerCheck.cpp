#include "application/HeavyControlScheduler.h"

#include <QByteArray>
#include <QCoreApplication>
#include <chrono>
#include <iostream>
#include <memory>
#include <optional>
#include <ratio>
#include <stdexcept>
#include <utility>
#include <vector>

namespace {
using namespace std::chrono_literals;
using Scheduler = rm27::application::HeavyControlScheduler;
using Time = Scheduler::Clock::time_point;

// Communication table 2-1 and the 0x0311 limit. Round up for whole nanoseconds.
constexpr auto period = std::chrono::ceil<std::chrono::nanoseconds>(
    std::chrono::duration<int, std::ratio<1, 75>>{1});
static_assert(period == 13'333'334ns);

void require(bool ok, const char *message)
{
    if (!ok) throw std::runtime_error(message);
}

struct Fixture {
    Time now{};
    std::optional<QByteArray> pending;
    std::vector<QByteArray> received;
    int pulls = 0;
    Scheduler scheduler{[this] {
        ++pulls;
        return std::exchange(pending, std::nullopt);
    }, [this] { return now; }};

    Fixture()
    {
        scheduler.setReceiver([this](QByteArray data) { received.push_back(std::move(data)); });
    }

    void submit(QByteArray data)
    {
        pending = std::move(data);
        scheduler.request();
    }
};

void boundariesAndDelay()
{
    Fixture f;
    f.scheduler.request(); // No data. This must not spend a send opportunity.
    f.submit(QByteArray{});
    require(f.received.size() == 1 && f.received.front().isEmpty(), "explicit empty lost");
    const int afterFirst = f.pulls;
    f.now += period - 1ns;
    f.submit("replace");
    QByteArray binary(60, '\0');
    binary[59] = static_cast<char>(0xff);
    f.submit(binary);
    require(f.pulls == afterFirst, "pulled pending bytes before 1/75 second");
    f.now += 1ns;
    f.scheduler.request();
    require(f.received.size() == 2 && f.received.back() == binary, "missed first legal nanosecond");

    f.submit("delayed");
    f.now += 8s;
    f.scheduler.request();
    f.submit("next");
    for (int i = 0; i < 20; ++i) f.scheduler.request();
    require(f.received.size() == 3 && f.received.back() == "delayed", "catch-up burst");
    const auto delivered = f.now;
    f.now -= 2s;
    f.scheduler.request();
    f.now = delivered + period - 1ns;
    f.scheduler.request();
    require(f.received.size() == 3, "rollback released pending value early");
    f.now += 1ns;
    f.scheduler.request();
    f.now += 1s;
    f.scheduler.request();
    require(f.received.size() == 4 && f.received.back() == "next", "lost or repeated after delay");
}

void delayedWrite()
{
    Fixture f;
    auto writes = std::make_shared<rm27::application::HeavyControlWriteClock>();
    f.scheduler.setReceiver([&](QByteArray data) { f.received.push_back(std::move(data)); }, writes);
    require(!writes->last() && writes->ready(f.now), "first transmission blocked");
    f.submit("first");
    f.now += 12ms;
    writes->record(f.now); // The transport caught up long after the receiver returned.
    f.now += 2ms;
    f.submit("intermediate");
    require(f.pulls == 1 && !writes->ready(f.now), "local completion bypassed delayed write");
    f.now = Time{} + 12ms + period - 1ns;
    f.submit("latest");
    require(f.pulls == 1 && !writes->ready(f.now), "early transmission");
    f.now += 1ns;
    require(writes->ready(f.now), "missed first safe transport slot");
    f.scheduler.request();
    require(f.pulls == 2 && f.received.back() == "latest", "late pull did not coalesce");

    // A completion between local admission and the transport lock must close
    // that slot. Cancellation, detaching or a stale timestamp cannot reopen it.
    f.now += 100ms;
    require(writes->ready(f.now), "unexpected busy slot");
    writes->record(f.now);
    writes->record(f.now - 2s);
    require(!writes->ready(f.now) && !writes->ready(f.now - 1s), "late completion ignored");
    f.scheduler.setReceiver({});
    f.scheduler.setReceiver([&](QByteArray data) { f.received.push_back(std::move(data)); });
    f.submit("new receiver");
    require(f.pulls == 2, "receiver switch lost the last write");
    f.now += period;
    f.scheduler.request();
    require(f.pulls == 3 && f.received.back() == "new receiver", "receiver switch lost the sample");
}

void sustainedOverload()
{
    Fixture f;
    f.now += 997ms; // Do not align bursts to whole-second windows.
    std::vector<Time> arrivals;
    f.scheduler.setReceiver([&](QByteArray data) {
        arrivals.push_back(f.now);
        f.received.push_back(std::move(data));
    });
    f.submit("start");
    for (int i = 1; i <= 300; ++i) {
        const auto start = f.now;
        for (int j = 1; j <= 40; ++j) {
            f.now = start + (period - 1ns) * j / 40;
            f.submit(QByteArray::number(i * 40 + j));
        }
        require(f.pulls == i, "overload consumed an intermediate value");
        f.now = start + period;
        f.scheduler.request();
        require(arrivals.size() == static_cast<std::size_t>(i + 1)
                    && f.received.back() == QByteArray::number(i * 40 + 40),
                "overload did not deliver exactly the latest sample");
        if (i >= 75)
            require(arrivals[i] - arrivals[i - 75] >= 1s, "more than 75 deliveries in one second");
    }
}

void cancelAndSwitch()
{
    Fixture f;
    f.submit("old");
    f.now += 1ms;
    f.submit("discard");
    f.pending.reset(); // The input owner clears the bytes.
    f.scheduler.cancel();
    f.submit("after cancel");
    require(f.received.size() == 1, "cancel reset rate limit");
    f.pending.reset();
    f.scheduler.setReceiver({});
    f.submit("disabled");
    f.pending.reset();
    QByteArray replacement;
    f.scheduler.setReceiver([&](QByteArray data) { replacement = std::move(data); });
    f.submit("new");
    require(f.received.size() == 1 && replacement.isEmpty(), "receiver switch reset rate limit");
    f.now = Time{} + period;
    f.scheduler.request();
    require(f.received.size() == 1 && replacement == "new", "receiver routing after restart");
}

void reentrantDelivery()
{
    Fixture f;
    f.scheduler.setReceiver([&](QByteArray data) {
        f.received.push_back(data);
        if (data == "first") {
            f.now += 50ms; // A slow receiver reenters after more than one period.
            f.submit("nested");
            f.now += 3ms;
        }
    });
    f.submit("first");
    f.now += period - 1ns;
    f.scheduler.request();
    require(f.received.size() == 1 && f.pulls == 1, "reentrant or early delivery");
    f.now += 1ns;
    f.scheduler.request();
    require(f.received.size() == 2 && f.received.back() == "nested", "nested sample lost");
}

void reentrantTake()
{
    Time now{};
    int deliveries = 0;
    int pulls = 0;
    Scheduler scheduler{[&] {
        if (++pulls == 1) scheduler.request();
        return QByteArray::number(pulls);
    }, [&] { return now; }};
    scheduler.setReceiver([&](QByteArray) { ++deliveries; });
    scheduler.request();
    require(deliveries == 1 && pulls == 1, "request in take bypassed the limit");
    now += period;
    scheduler.request();
    require(deliveries == 2 && pulls == 2, "nested request blocked later deliveries");

    for (int operation = 0; operation < 3; ++operation) {
        auto receive = [&](QByteArray) { ++deliveries; };
        Scheduler changing{[&] {
            if (operation == 0) changing.cancel();
            if (operation == 1) changing.setReceiver({});
            if (operation == 2) changing.setReceiver(receive);
            return QByteArray("stale");
        }};
        changing.setReceiver(receive);
        changing.request();
        require(deliveries == 2, "cancelled sample reached a receiver");
    }
}

void detachLastOwner()
{
    auto owner = std::make_shared<Scheduler>([] { return QByteArray("data"); });
    std::weak_ptr<Scheduler> weak = owner;
    int calls = 0;
    owner->setReceiver([keep = owner, &calls](QByteArray) {
        ++calls;
        keep->setReceiver({});
    });
    auto *scheduler = owner.get();
    owner.reset(); // The callback holds the only remaining reference.
    require(!weak.expired(), "receiver did not retain the scheduler");
    scheduler->request();
    require(weak.expired() && calls == 1, "detaching the last owner kept the scheduler alive");
}

void destroyDuringCallback()
{
    for (bool duringTake : {true, false}) {
        std::unique_ptr<Scheduler> scheduler;
        int deliveries = 0;
        scheduler = std::make_unique<Scheduler>([&] {
            if (duringTake) scheduler.reset();
            return QByteArray("sample");
        });
        scheduler->setReceiver([&](QByteArray) {
            ++deliveries;
            scheduler.reset();
        });
        scheduler->request();
        require(!scheduler && deliveries == (duringTake ? 0 : 1), "destruction during delivery");
    }
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        boundariesAndDelay();
        delayedWrite();
        sustainedOverload();
        cancelAndSwitch();
        reentrantDelivery();
        reentrantTake();
        destroyDuringCallback();
        detachLastOwner();
        std::cout << "Heavy control scheduler checks passed (75 Hz, 12000 overload samples)\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
