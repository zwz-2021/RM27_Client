#include "ClientViewModel.h"

#include "DisplayText.h"
#include "application/SessionTopics.h"

#include <utility>

namespace rm27::presentation {

QString ClientViewModel::customByteSummary() const
{
    const auto &sample = session_.basicState().customByteBlock;
    const auto *block = fresh(sample);
    if (!block) {
        return status(sample);
    }
    // §2.2.20 长度只计二进制内容，一个值为 0 的字节不能按空字符串处理。
    if (!block->data) {
        return QStringLiteral("未提供数据字段");
    }
    const auto contentBytes = block->data->size();
    return contentBytes ? QStringLiteral("%1 字节").arg(contentBytes) : QStringLiteral("0 字节（空）");
}

void ClientViewModel::refreshOverviewRows()
{
    auto modules = buildModuleRows();
    auto topics = buildTopicRows(TopicDetail::Overview);
    const bool modulesChanged = modules != moduleRows_;
    const bool topicsChanged = topics != visibleTopicRows_;

    // 两组列表先一起替换。任一信号触发的读取都应看到同一次同步的结果。
    if (modulesChanged) {
        moduleRows_ = std::move(modules);
    }
    if (topicsChanged) {
        visibleTopicRows_ = std::move(topics);
    }
    if (modulesChanged) {
        emit moduleRowsChanged();
    }
    if (topicsChanged) {
        emit visibleTopicRowsChanged();
    }
}

QVariantList ClientViewModel::topicStates() const
{
    return buildTopicRows(TopicDetail::Diagnostics);
}

QVariantList ClientViewModel::buildTopicRows(TopicDetail detail) const
{
    QVariantList entries;
    const auto append = [&](const QString &topic, const auto &sample) {
        QVariantMap row{
            {QStringLiteral("topic"), topic},
            {QStringLiteral("state"), status(sample)},
            {QStringLiteral("received"), sample.value.has_value()},
            {QStringLiteral("stale"), sample.stale}
        };
        if (detail == TopicDetail::Diagnostics) {
            row.insert(QStringLiteral("receivedAtMs"), static_cast<qlonglong>(sample.receivedAtMs));
        }
        if (topic == QStringLiteral("RobotPosition") && session_.receivesOwnPosition()) {
            row.insert(QStringLiteral("detail"), positionDiagnostic(session_.basicState().robotPosition));
        }
        entries.append(std::move(row));
    };
    application::visitSessionTopics(session_, application::TopicScope::ForSeat, append);
    return entries;
}

} // namespace rm27::presentation
