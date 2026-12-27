#include "ClientViewModel.h"

#include "DisplayText.h"
#include "domain/PositionAccess.h"

namespace rm27::presentation {

namespace {

QString rejectionNotice(const domain::PositionReading &reading)
{
    using Reason = domain::PositionReading::Rejection;
    switch (reading.rejection) {
    case Reason::None: return {};
    case Reason::MissingOwner: return QStringLiteral("已忽略缺少归属的位置");
    case Reason::UnknownOwner: return QStringLiteral("已忽略未知编号 %1").arg(number(reading.rejectedOwner));
    case Reason::OtherRobot: return QStringLiteral("已忽略其他机器人 %1").arg(number(reading.rejectedOwner));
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
    const auto notice = rejectionNotice(reading);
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

} // namespace rm27::presentation
