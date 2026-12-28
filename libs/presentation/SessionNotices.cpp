#include "ClientViewModel.h"

#include "DisplayText.h"

#include <utility>

namespace rm27::presentation {

namespace {

void appendNotice(QVariantList &rows, const QString &key, const QString &text, bool warning = true)
{
    rows.append(QVariantMap{
        {QStringLiteral("key"), key},
        {QStringLiteral("text"), text},
        {QStringLiteral("warning"), warning}
    });
}

void appendMatchNotices(QVariantList &rows, const domain::BasicState &state, const QString &stage)
{
    const auto *game = fresh(state.game);
    if (!game) {
        appendNotice(rows, QStringLiteral("game"), state.game.stale
            ? QStringLiteral("比赛状态已过期") : QStringLiteral("等待比赛状态"));
        return;
    }
    if (game->current_stage) {
        appendNotice(rows, QStringLiteral("stage"), stage, false);
    } else {
        appendNotice(rows, QStringLiteral("stage"), QStringLiteral("阶段未提供"));
    }
    // 暂停可与准备、自检或复活同时出现，不能用一个弹窗覆盖其他事实。
    if (game->is_paused == true) {
        appendNotice(rows, QStringLiteral("paused"), QStringLiteral("比赛暂停"));
    }
}

} // namespace

QVariantList ClientViewModel::buildSessionNotices() const
{
    QVariantList rows;
    if (preview()) {
        appendNotice(rows, QStringLiteral("preview"), QStringLiteral("开发预览 · 无外部比赛数据"), false);
        return rows;
    }
    if (!mode_ || session_.connectionState() != domain::ConnectionState::Connected) {
        appendNotice(rows, QStringLiteral("connection"),
                     mode_ ? connectionText() : QStringLiteral("连接配置不可用"));
        return rows;
    }

    const auto &state = session_.basicState();
    const auto *robot = fresh(state.robotStatic);
    if (!robot) {
        auto issue = seatIdentityIssue();
        if (const auto id = session_.rejectedRobotId()) {
            issue += QStringLiteral(" · 期望 %1，实收 %2").arg(configuredRobotId()).arg(*id);
        }
        appendNotice(rows, QStringLiteral("identity"), issue.isEmpty() ? QStringLiteral("等待本机身份") : issue);
    } else if (robot->hasTypeMismatch()) {
        appendNotice(rows, QStringLiteral("type"), QStringLiteral("机器人类型与编号不符"));
    }

    appendMatchNotices(rows, state, gameText());
    const auto *respawn = fresh(state.robotRespawn);
    if (robot && respawn && respawn->is_pending_respawn == true) {
        // 读条已满也不代表复活成功，资格和费用在原工作台分别显示。
        appendNotice(rows, QStringLiteral("respawn"), respawnProgressRatio() >= 1
            ? QStringLiteral("复活读条已满，等待确认") : QStringLiteral("待复活"));
    }
    if (state.penaltyInfo.value) {
        // P-005 缺少受罚对象和生效时刻，只标识最近收到的消息。
        appendNotice(rows, QStringLiteral("penalty"), QStringLiteral("最近判罚 · ") + penaltyStatusText());
    }
    return rows;
}

void ClientViewModel::refreshSessionNotices()
{
    auto notices = buildSessionNotices();
    if (notices != sessionNotices_) {
        sessionNotices_ = std::move(notices);
        emit sessionNoticesChanged();
    }
}

} // namespace rm27::presentation
