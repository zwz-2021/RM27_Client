#pragma once

#include <QByteArray>
#include <QJsonDocument>
#include <array>
#include <functional>
#include <vector>

namespace rm27::client {

// 本机长回放按需启用。只留有限的时间和摘要，输入与输出分别编号。
class SimulationVideoTimeline final {
public:
    static constexpr int Limit = 131072;
    static constexpr int Batch = 1024;

    struct Sample {
        // 界面线程写入交付时刻。摘要线程只写图像尺寸和摘要，等它退出后才可汇总。
        qint64 timeNs = -1;
        quint32 first = 0, second = 0; // 输入为帧号与字节数，输出为宽和高。
        std::array<char, 32> digest{};
        void setContent(quint32 firstValue, quint32 secondValue, const QByteArray &sha256);
    };
    using Log = std::function<void(const QString &, const QJsonDocument &)>;

    SimulationVideoTimeline();
    // 序号从 1 开始，越界返回空。样本由本对象持有，写出后归零。
    Sample *input(qint64 index);
    Sample *picture(qint64 index);
    void writeAndClear(qint64 inputs, qint64 pictures, const Log &log);

private:
    std::vector<Sample> inputs_, pictures_;
};

} // namespace rm27::client
