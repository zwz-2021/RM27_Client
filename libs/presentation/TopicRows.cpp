#include "ClientViewModel.h"

#include "DisplayText.h"
#include "ReadingFields.h"
#include "application/SessionTopics.h"

#include <QByteArray>
#include <QHash>
#include <utility>

namespace rm27::presentation {
namespace {

// HUD 用短名称说明哪一路受影响。订阅范围只由会话决定，明细保留原始 Topic。
QString topicLabel(const QString &topic)
{
    static const QHash<QString, QString> names{
        {"GameStatus", "比赛状态"}, {"GlobalUnitStatus", "全局单位"},
        {"GlobalLogisticsStatus", "全局后勤"}, {"GlobalSpecialMechanism", "特殊机制"},
        {"Event", "比赛事件"}, {"RobotStaticStatus", "静态身份"},
        {"RobotDynamicStatus", "本机动态"}, {"RobotModuleStatus", "机器人模块"},
        {"RobotInjuryStat", "受伤统计"}, {"RobotRespawnStatus", "复活状态"},
        {"Buff", "增益"}, {"PenaltyInfo", "判罚"}, {"CustomByteBlock", "自定义下行"},
        {"RobotPosition", "位置"}, {"RobotPathPlanInfo", "路径"},
        {"MapClickInfo", "地图标记"}, {"RadarInfoToClient", "雷达"},
        {"RuneStatusSync", "能量机关"}, {"RobotPerformanceSelectionSync", "性能同步"},
        {"TechCoreMotionStateSync", "科技核心"}, {"SentryStatusSync", "哨兵姿态"},
        {"SentryCtrlResult", "哨兵干预结果"}, {"DartSelectTargetStatusSync", "飞镖状态"}
    };
    return names.value(topic, topic);
}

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
        } else {
            row.insert(QStringLiteral("label"), topicLabel(topic));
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
