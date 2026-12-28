#pragma once

#include "LinkDiagnostics.h"

#include <QElapsedTimer>
#include <QFutureWatcher>
#include <QJsonArray>
#include <QTimer>

#include <functional>

namespace rm27::presentation {
class ClientViewModel;
}

namespace rm27::client {

// 由组合根在 UI 线程持有。采样回调只返回已脱敏的状态，后台仅写入独立副本。
// 必须先于展示模型和采样对象销毁。析构取消未完成的采样，等待已提交的写入。
class LinkRecorder final {
public:
    LinkRecorder(presentation::ClientViewModel &model, std::function<QJsonObject()> capture);
    ~LinkRecorder();

private:
    void startSeries();
    void takeSample();
    void write(const QJsonObject &document, bool series);

    presentation::ClientViewModel &model_;
    std::function<QJsonObject()> capture_;
    QFutureWatcher<SnapshotSaveResult> writer_;
    QTimer timer_;
    QElapsedTimer clock_;
    QJsonArray samples_;
};

} // namespace rm27::client
