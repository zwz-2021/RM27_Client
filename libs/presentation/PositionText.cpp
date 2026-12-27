#include "ClientViewModel.h"

#include "DisplayText.h"
#include "domain/PositionAccess.h"

namespace rm27::presentation {

namespace {

enum class PositionContext { Summary, Field };

QString rejectionNotice(const domain::PositionReading &reading, PositionContext context)
{
    const bool field = context == PositionContext::Field;
    using Reason = domain::PositionReading::Rejection;
    switch (reading.rejection) {
    case Reason::None: return {};
    case Reason::MissingOwner:
        return field ? QStringLiteral("已忽略未提供编号的位置") : QStringLiteral("已忽略缺少归属的位置");
    case Reason::UnknownOwner:
        return (field ? QStringLiteral("已忽略未知编号 %1 的位置") : QStringLiteral("已忽略未知编号 %1"))
            .arg(number(reading.rejectedOwner));
    case Reason::OtherRobot:
        return (field ? QStringLiteral("已忽略其他编号 %1 的位置") : QStringLiteral("已忽略其他机器人 %1"))
            .arg(number(reading.rejectedOwner));
    case Reason::NonFinite: return QStringLiteral("已忽略非有限坐标或朝向");
    }
    Q_UNREACHABLE();
}

QString positionSummary(const QString &title, const domain::PositionReading &reading)
{
    auto text = title + status(reading.sample);
    if (const auto *raw = fresh(reading.sample)) {
        const auto yaw = raw->yaw ? float32Text(raw->yaw) + QStringLiteral("°") : missing;
        text += QStringLiteral(" · X %1 m  Y %2 m  Z %3 m  朝向 %4")
                    .arg(float32Text(raw->x), float32Text(raw->y), float32Text(raw->z), yaw);
        if (raw->outsideField()) {
            text += QStringLiteral(" · 超出场地");
        }
    }
    // 拒收原因属于后到的包。只追加提示，不替换已确认归属的读数和收到时间。
    const auto notice = rejectionNotice(reading, PositionContext::Summary);
    if (!notice.isEmpty()) {
        text += QStringLiteral(" · ") + notice;
    }
    return text;
}

} // namespace

QString ClientViewModel::sentryPositionText() const
{
    const auto receiver = domain::identifyRobot(session_.robotId());
    if (!session_.receivesSentryPosition() || !receiver) {
        return {};
    }

    const auto title = QStringLiteral("己方哨兵 %1 · ").arg(domain::sentryRobotId(receiver->team));
    const auto issue = seatIdentityIssue();
    if (!issue.isEmpty()) {
        return title + issue;
    }
    const auto &state = session_.basicState();
    if (!state.robotStatic.value) {
        return title + QStringLiteral("等待指挥席身份");
    }
    return positionSummary(title, state.sentryPosition);
}

QString ClientViewModel::heavyPositionText() const
{
    if (!heavySeat() || !session_.receivesOwnPosition() || !session_.draftGeneration()) {
        return {};
    }
    const auto title = QStringLiteral("重装 %1 本机位置 · ").arg(session_.robotId());
    return positionSummary(title, session_.basicState().robotPosition);
}

QString ClientViewModel::positionDiagnostic(const domain::PositionReading &reading)
{
    QStringList details;
    if (reading.sample.value && reading.sample.value->outsideField()) {
        details << (reading.sample.stale ? QStringLiteral("上次本机坐标超出场地范围")
                                        : QStringLiteral("本机坐标超出场地范围"));
    }
    const auto notice = rejectionNotice(reading, PositionContext::Field);
    if (!notice.isEmpty()) {
        details << notice;
    }
    return details.join(QStringLiteral(" · "));
}

QVariantMap ClientViewModel::fieldPositionReadout(const domain::PositionReading &reading)
{
    const auto *data = fresh(reading.sample);
    QVariantMap row{
        {QStringLiteral("state"), status(reading.sample)},
        {QStringLiteral("detail"), positionDiagnostic(reading)},
        {QStringLiteral("x"), data ? float32Text(data->x) : missing},
        {QStringLiteral("y"), data ? float32Text(data->y) : missing},
        {QStringLiteral("z"), data ? float32Text(data->z) : missing},
        {QStringLiteral("yaw"), data ? float32Text(data->yaw) : missing}
    };
    // 自绘图层可直接使用原始米值与角度。场外点也保留原值，投影时再拒绝。
    if (data) {
        const auto put = [&row](const QString &key, const std::optional<float> &value) {
            if (value) {
                row.insert(key, *value);
            }
        };
        put(QStringLiteral("xMetres"), data->x);
        put(QStringLiteral("yMetres"), data->y);
        put(QStringLiteral("zMetres"), data->z);
        put(QStringLiteral("yawDegrees"), data->yaw);
    }
    return row;
}

} // namespace rm27::presentation
