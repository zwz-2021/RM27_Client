#include "ClientViewModel.h"

#include "DisplayText.h"
#include "ReadingFields.h"
#include "application/SessionTopics.h"

#include <QByteArray>
#include <utility>

namespace rm27::presentation {
namespace {

void appendSubscription(QVariantMap &row, const application::ClientSession &session, const QString &topic)
{
    const auto reply = session.subscriptionReply(topic);
    using State = application::SubscriptionReply::State;
    QString code;
    QString text;
    switch (reply.state) {
    case State::Granted:
        code = QStringLiteral("granted");
        text = QStringLiteral("已订阅 · QoS %1").arg(reply.grantedQos);
        row.insert(QStringLiteral("grantedQos"), reply.grantedQos);
        break;
    case State::Denied:
        code = QStringLiteral("denied");
        text = QStringLiteral("订阅被拒绝");
        break;
    case State::Failed:
        code = QStringLiteral("failed");
        text = QStringLiteral("订阅失败");
        break;
    case State::Pending:
        if (session.connectionState() == domain::ConnectionState::Subscribing) {
            code = QStringLiteral("pending");
            text = QStringLiteral("等待订阅确认");
        } else {
            code = QStringLiteral("unconfirmed");
            text = QStringLiteral("未确认订阅");
        }
        break;
    }
    row.insert(QStringLiteral("subscription"), code);
    row.insert(QStringLiteral("subscriptionText"), text);
}

} // namespace

QVariantMap ClientViewModel::customByteReading() const
{
    return readingFields(session_.basicState().customByteBlock, [](QVariantMap &fields, const auto &block) {
        fields.insert(QStringLiteral("hasData"), block.data.has_value());
        if (block.data) {
            // 只在读取这个属性时复制载荷，不能把队内二进制内容写进诊断快照。
            const auto bytes = QByteArray::fromStdString(*block.data);
            fields.insert(QStringLiteral("dataBytes"), bytes.size());
            fields.insert(QStringLiteral("data"), bytes);
        }
    });
}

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
        if (!preview()) {
            appendSubscription(row, session_, topic);
        }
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
