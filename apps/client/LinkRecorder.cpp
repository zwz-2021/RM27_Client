#include "LinkRecorder.h"

#include "presentation/ClientViewModel.h"

#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QtConcurrentRun>

#include <utility>

namespace rm27::client {
namespace {

// 每秒一条对应链路计数的窗口。第一条立即采集，事件循环忙时以实际偏移为准。
constexpr int intervalMs = 1000;
constexpr int sampleCount = 6;

} // namespace

LinkRecorder::LinkRecorder(presentation::ClientViewModel &model, std::function<QJsonObject()> capture)
    : model_(model), capture_(std::move(capture))
{
    model_.setDiagnosticSnapshotSaver([this] { write(capture_(), false); });
    model_.setLinkSeriesSaver([this] { startSeries(); });
    timer_.setInterval(intervalMs);
    timer_.setTimerType(Qt::PreciseTimer);
    QObject::connect(&timer_, &QTimer::timeout, &timer_, [this] { takeSample(); });
    QObject::connect(&model_, &presentation::ClientViewModel::stateChanged, &timer_, [this] {
        // 保留同一次运行中的自动重连过程，手动停止后不把下一次启动拼到旧记录里。
        if (timer_.isActive() && !model_.active()) {
            timer_.stop();
            samples_ = {};
            model_.finishDiagnosticSnapshotSave(false, QStringLiteral("数据源已停，本次采样取消。"));
        }
    });
    QObject::connect(&writer_, &QFutureWatcher<SnapshotSaveResult>::finished, &writer_, [this] {
        const auto saved = writer_.result();
        model_.finishDiagnosticSnapshotSave(saved.success, saved.success ? saved.path : saved.error);
    });
}

LinkRecorder::~LinkRecorder()
{
    timer_.stop();
    model_.setDiagnosticSnapshotSaver({});
    model_.setLinkSeriesSaver({});
    writer_.waitForFinished();
}

void LinkRecorder::startSeries()
{
    if (!model_.active() || model_.preview()) {
        model_.finishDiagnosticSnapshotSave(false, QStringLiteral("请先启动 MQTT 数据源。"));
        return;
    }
    samples_ = {};
    clock_.start();
    timer_.start();
    takeSample();
}

void LinkRecorder::takeSample()
{
    const auto offsetMs = clock_.elapsed();
    auto point = capture_();
    point.insert(QStringLiteral("offset_ms"), offsetMs);
    samples_.append(point);
    if (samples_.size() < sampleCount) {
        return;
    }
    timer_.stop();
    const QJsonObject series{
        {"schema_version", 1},
        {"scope", "link_status_series"},
        {"build", QCoreApplication::applicationVersion()},
        {"video_enabled", model_.videoReception()},
        {"offset_clock", "monotonic_ms_since_start"},
        {"interval_ms", intervalMs},
        {"samples", samples_}
    };
    samples_ = {};
    write(series, true);
}

void LinkRecorder::write(const QJsonObject &document, bool series)
{
    const auto name = series ? QStringLiteral("link-series.json") : QStringLiteral("link-snapshot.json");
    const auto path = QFileInfo(model_.logPath()).absoluteDir().filePath(name);
    writer_.setFuture(QtConcurrent::run([path, document, series] {
        return series ? saveLinkSeries(path, document) : saveLinkDiagnostics(path, document);
    }));
}

} // namespace rm27::client
