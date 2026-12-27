#pragma once

#include <QByteArray>
#include <QJsonDocument>
#include <array>
#include <functional>
#include <vector>

namespace rm27::client {

// Opt-in, fixed-size evidence for a long local simulation. No queued pixels,
// packet contents or assumption that input N produced output N.
class SimulationVideoTimeline final {
public:
    static constexpr int Limit = 131072;
    static constexpr int Batch = 1024;

    struct Sample {
        // The pixel hash worker writes the two fields and digest. Only the GUI
        // writes timeNs. Both workers have joined before writeAndClear().
        qint64 timeNs = -1;
        quint32 first = 0, second = 0; // wire ID and size, or width and height
        std::array<char, 32> digest{};
        void setContent(quint32 a, quint32 b, const QByteArray &sha256);
    };
    using Log = std::function<void(const QString &, const QJsonDocument &)>;

    SimulationVideoTimeline();
    Sample *input(qint64 index);
    Sample *picture(qint64 index);
    void writeAndClear(qint64 inputs, qint64 pictures, const Log &log);

private:
    std::vector<Sample> inputs_, pictures_;
};

} // namespace rm27::client
