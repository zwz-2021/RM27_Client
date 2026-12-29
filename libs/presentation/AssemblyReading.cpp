#include "ClientViewModel.h"

#include "DisplayText.h"
#include "domain/AssemblySteps.h"

#include <utility>

namespace rm27::presentation {

namespace {

using AssemblyProgress = application::ClientSession::AssemblyProgress;

QString prerequisiteLabel(domain::AssemblyPrerequisite state)
{
    using State = domain::AssemblyPrerequisite;
    switch (state) {
    case State::NotRequired: return QStringLiteral("无前置");
    case State::Met: return QStringLiteral("已满足");
    case State::NotMet: return QStringLiteral("未达到");
    case State::Unknown: return QStringLiteral("未知");
    }
    Q_UNREACHABLE();
}

QString restrictionLabel(const domain::AssemblyRestrictions &limits)
{
    QStringList reasons;
    if (limits.tooEarly) {
        reasons << QStringLiteral("时间未到");
    }
    if (limits.needsPrevious) {
        reasons << QStringLiteral("上一级未完成");
    }
    if (limits.alreadyCompleted) {
        reasons << QStringLiteral("本局已完成，不能重复");
    }
    if (limits.timeUnknown) {
        reasons << QStringLiteral("时间未知");
    }
    if (limits.historyUnknown) {
        reasons << QStringLiteral("成功记录未知");
    }
    return reasons.isEmpty() ? QStringLiteral("已满足") : reasons.join(QStringLiteral("、"));
}

QVariantMap rewardRow(unsigned level, domain::NextAssemblyReward next)
{
    using Next = domain::NextAssemblyReward;
    const auto &rule = domain::assemblyRewards[level - 1];
    const auto repeat = rule.repeatCoinsPer10s;
    const auto levelAfter = domain::heavyLevelByDifficulty[level];
    QString code;
    QString branch;
    switch (next) {
    case Next::Unknown:
        code = QStringLiteral("unknown");
        branch = QStringLiteral("记录未知");
        break;
    case Next::First:
        code = QStringLiteral("first");
        branch = QStringLiteral("尚未完成");
        break;
    case Next::Repeat:
        code = QStringLiteral("repeat");
        branch = QStringLiteral("已完成，可重复计收益");
        break;
    case Next::Exhausted:
        code = QStringLiteral("exhausted");
        branch = QStringLiteral("本局已完成，不能再选");
        break;
    }

    auto effects = QStringLiteral("首次 +%1").arg(rule.firstCoinsPer10s);
    effects += repeat ? QStringLiteral("，重复 +%1").arg(*repeat) : QStringLiteral("，仅一次");
    if (levelAfter != domain::heavyLevelByDifficulty[level - 1]) {
        effects += QStringLiteral(" · 重装升至 %1 级").arg(levelAfter);
    }
    if (rule.defensePercent) {
        effects += QStringLiteral(" · 防御 %1%").arg(rule.defensePercent);
    }
    if (rule.unlocksLauncher) {
        effects += QStringLiteral(" · 解锁 42 mm");
    }

    QVariantMap row{
        {QStringLiteral("difficulty"), level}, {QStringLiteral("next"), code},
        {QStringLiteral("firstCoinsPer10s"), rule.firstCoinsPer10s},
        {QStringLiteral("heavyLevel"), levelAfter}, {QStringLiteral("teamLevelCap"), levelAfter},
        {QStringLiteral("defensePercent"), rule.defensePercent},
        {QStringLiteral("unlocksLauncher"), rule.unlocksLauncher},
        {QStringLiteral("text"), QStringLiteral("%1 级 · %2 · %3").arg(level).arg(branch, effects)}
    };
    if (repeat) {
        row.insert(QStringLiteral("repeatCoinsPer10s"), *repeat);
    }
    return row;
}

void addDifficultyChecks(QVariantMap &reading, const std::optional<AssemblyProgress> &progress,
                         const domain::TechCoreMotionStateSync *core)
{
    // 无身份时保留各档占位，便于界面按难度编号取值。限时、前置和本局限次各自独立。
    QStringList prerequisites;
    QStringList restrictions;
    QStringList selectionBlocks;
    QVariantList rewards;
    for (unsigned level = 1; level <= domain::maxAssemblyDifficulty; ++level) {
        selectionBlocks << (progress
            ? application::ClientSession::assemblyLevelRestriction(level, *progress, core)
            : QStringLiteral("等待本席身份。"));
        rewards.append(rewardRow(level, progress ? progress->rewardFor(level) : domain::NextAssemblyReward::Unknown));
        prerequisites << (progress ? prerequisiteLabel(progress->prerequisites[level - 1]) : missing);
        const auto limits = progress ? progress->restrictionsFor(level) : std::nullopt;
        restrictions << (limits ? restrictionLabel(*limits) : missing);
    }
    reading.insert(QStringLiteral("rewards"), rewards);
    reading.insert(QStringLiteral("prerequisites"), prerequisites);
    reading.insert(QStringLiteral("limits"), restrictions);
    reading.insert(QStringLiteral("selectionBlocks"), selectionBlocks);
}

QString assemblyUpgradeLabel(const std::optional<AssemblyProgress> &progress)
{
    if (!progress) {
        return {};
    }
    if (!progress->upgrade) {
        return QStringLiteral("最高成功难度未知，暂不能核对升级。");
    }
    const auto &upgrade = *progress->upgrade;
    auto text = QStringLiteral("最高成功 %1 级 · 重装应为 %2 级 · 全队等级上限 %3 级。")
                    .arg(upgrade.completed).arg(upgrade.heavyLevel).arg(upgrade.teamLevelCap);
    if (!upgrade.reportedLevel) {
        return text + QStringLiteral("等待本局实收等级。");
    }
    text += QStringLiteral("重装实收 %1 级，").arg(*upgrade.reportedLevel);
    return text + (*upgrade.reportedLevel == upgrade.heavyLevel
        ? QStringLiteral("与规则相符。") : QStringLiteral("与规则不符，请核对两项同步。"));
}

QString assemblyChangeLabel(const std::optional<AssemblyProgress> &progress)
{
    if (!progress || !progress->change) {
        return missing;
    }
    const auto &change = *progress->change;
    const auto maximum = change.maximum ? QStringLiteral("不得超过 %1 级").arg(*change.maximum)
                                        : QStringLiteral("可选上限未知");
    using Lock = domain::AssemblyChangeLimits::Lock;
    switch (change.lock) {
    case Lock::Locked: return maximum + QStringLiteral("。能量单元已放入，已选难度不得更改。");
    case Lock::NoUnit: return maximum + QStringLiteral("。尚未放入，仍需核对其他条件。");
    case Lock::Unknown: return maximum + QStringLiteral("。放入状态未知，无法确认能否改档。");
    }
    Q_UNREACHABLE();
}

QString levelFourCompletionLabel(const std::optional<AssemblyProgress> &progress)
{
    if (!progress) {
        return missing;
    }
    using State = domain::AssemblyLevelFourCompletion;
    switch (progress->levelFourCompletion) {
    case State::Completed: return QStringLiteral("已完成");
    case State::NotCompleted: return QStringLiteral("未完成");
    case State::Unknown: return QStringLiteral("未知");
    }
    Q_UNREACHABLE();
}

QString remainingTimeText(std::optional<std::uint32_t> seconds)
{
    return seconds ? QStringLiteral("%1 秒").arg(*seconds) : QStringLiteral("未提供");
}

void addStepRows(QVariantMap &reading, const domain::TechCoreMotionStateSync *core)
{
    using State = domain::AssemblyStepState;
    QVariantList rows;
    for (unsigned level = 1; level <= domain::maxAssemblyDifficulty; ++level) {
        const auto steps = *domain::assemblySteps(level, core);
        QVariantMap row{{QStringLiteral("difficulty"), level}, {QStringLiteral("dualCore"), steps.dualCore}};
        QStringList parts;
        const auto add = [&](const QString &key, const QString &label, State state) {
            switch (state) {
            case State::NotRequired:
                row.insert(key, QStringLiteral("notRequired"));
                break;
            case State::Unknown:
                row.insert(key, QStringLiteral("unknown"));
                parts << label + QStringLiteral("待核");
                break;
            case State::Pending:
                row.insert(key, QStringLiteral("pending"));
                parts << label + QStringLiteral("未完成");
                break;
            case State::Reported:
                row.insert(key, QStringLiteral("reported"));
                parts << label + QStringLiteral("已报告");
                break;
            }
        };
        add(QStringLiteral("pose"), QStringLiteral("到位"), steps.pose);
        add(QStringLiteral("insertion"), QStringLiteral("放入"), steps.insertion);
        add(QStringLiteral("translation"), QStringLiteral("平移"), steps.translation);
        add(QStringLiteral("rotation"), QStringLiteral("旋转"), steps.rotation);
        if (steps.dualCore) {
            row.insert(QStringLiteral("totalSeconds"), domain::dualCoreWindowSeconds);
            row.insert(QStringLiteral("pairSeconds"), domain::pairedStepWindowSeconds);
            parts << QStringLiteral("到位后 %1 秒内完成双核心，步骤 2、3、5、6 分别相隔不超过 %2 秒")
                         .arg(domain::dualCoreWindowSeconds).arg(domain::pairedStepWindowSeconds);
        }
        row.insert(QStringLiteral("text"), QStringLiteral("%1 级 · %2").arg(level).arg(parts.join(QStringLiteral("、"))));
        rows.append(row);
    }
    reading.insert(QStringLiteral("steps"), rows);
}

void addOpponentLimit(QVariantMap &reading, const domain::TechCoreMotionStateSync *core)
{
    using Limit = domain::OpponentAssemblyLimit;
    QString code;
    QString text;
    switch (domain::opponentLimitIfApplicable(core)) {
    case Limit::Unknown:
        code = QStringLiteral("unknown");
        text = QStringLiteral("对方限制待核");
        break;
    case Limit::None:
        code = QStringLiteral("none");
        text = QStringLiteral("对方空闲，仍需核对己方选档条件");
        break;
    case Limit::LevelFourOnly:
        code = QStringLiteral("levelFourOnly");
        text = QStringLiteral("对方正在装配一至三级，仅限制己方选择四级");
        break;
    case Limit::AllLevels:
        code = QStringLiteral("allLevels");
        text = QStringLiteral("对方正在装配四级，己方各档均不得进入装配流程");
        break;
    }
    reading.insert(QStringLiteral("opponentLimitIfApplicable"), code);
    reading.insert(QStringLiteral("opponentRule"), QStringLiteral("仅己方四级装配可用时有效。%1。").arg(text));
}

void addCoreStatus(QVariantMap &reading, const domain::TechCoreMotionStateSync *core)
{
    static const QStringList difficulties{QStringLiteral("未知值 0"), QStringLiteral("1 级"), QStringLiteral("2 级"),
                                          QStringLiteral("3 级"), QStringLiteral("4 级")};
    static const QStringList positions{QStringLiteral("未知值 0"), QStringLiteral("1 · 初始位置"),
                                       QStringLiteral("2 · 运动中"), QStringLiteral("3 · 已到达对应位姿")};
    static const QStringList putin{QStringLiteral("0 · 未放入"), QStringLiteral("1 · 已放入")};
    static const QStringList move{QStringLiteral("0 · 未平移"), QStringLiteral("1 · 已平移")};
    static const QStringList rotate{QStringLiteral("0 · 未旋转"), QStringLiteral("1 · 已旋转")};
    static const QStringList enemy{QStringLiteral("0 · 当前未在装配"), QStringLiteral("1 · 正在装配非四级"),
                                   QStringLiteral("2 · 正在装配四级")};

    // §2.2.22 核心运动或到位只供操作手核实，不能当作本机已开始或所选难度。
    reading.insert(QStringLiteral("motionReported"), core && core->movingOrInPosition());
    reading.insert(QStringLiteral("opponentApplicable"),
                   core && core->maximum_difficulty_level == domain::maxAssemblyDifficulty);
    // 两个时长只列实收秒数，最高可选难度不能证明正在进行四级装配。
    reading.insert(QStringLiteral("difficulty"), core ? reportedName(core->maximum_difficulty_level, difficulties) : missing);
    reading.insert(QStringLiteral("position"), core ? reportedName(core->basic_state, positions) : missing);
    reading.insert(QStringLiteral("putin"), core ? reportedName(core->putin_state, putin) : missing);
    reading.insert(QStringLiteral("move"), core ? reportedName(core->move_state, move) : missing);
    reading.insert(QStringLiteral("rotate"), core ? reportedName(core->rotate_state, rotate) : missing);
    reading.insert(QStringLiteral("enemy"), core ? reportedName(core->enemy_core_status, enemy) : missing);
    reading.insert(QStringLiteral("total"), core ? remainingTimeText(core->remain_time_all) : missing);
    reading.insert(QStringLiteral("step"), core ? remainingTimeText(core->remain_time_step) : missing);
}

void addAssemblyProgress(QVariantMap &reading, const std::optional<AssemblyProgress> &progress,
                         const domain::BasicState &state)
{
    const auto timeLimit = progress ? progress->timeLimit : std::nullopt;
    // 只控制比赛中人工核对入口的显示，时钟有效不代表检卡或允许提交。
    reading.insert(QStringLiteral("hasMatchClock"), timeLimit.has_value());
    reading.insert(QStringLiteral("timeLimit"), timeLimit ? QStringLiteral("%1 级").arg(*timeLimit) : missing);
    reading.insert(QStringLiteral("changeLimits"), assemblyChangeLabel(progress));
    reading.insert(QStringLiteral("upgrade"), assemblyUpgradeLabel(progress));
    reading.insert(QStringLiteral("levelFourCompletion"), levelFourCompletionLabel(progress));

    // 装配结果和进入缓冲区是两类独立事件。收到进入通知本身不启动本地倒计时。
    const auto result = state.lastAssemblyResult;
    const auto notice = result ? assemblyResultDescription(*result) : QStringLiteral("未收到");
    const auto entry = state.receivedHeavyBufferEntry ? QStringLiteral("已收到") : QStringLiteral("未收到");
    reading.insert(QStringLiteral("assemblyResult"), progress ? notice : missing);
    if (progress && result) {
        reading.insert(QStringLiteral("assemblyResultCode"), static_cast<int>(*result));
    }
    reading.insert(QStringLiteral("bufferEntry"), progress ? entry : missing);
    reading.insert(QStringLiteral("bufferEntryReported"), progress && state.receivedHeavyBufferEntry);
}

} // namespace

void ClientViewModel::refreshTechCoreReading()
{
    QVariantMap next;
    if (heavySeat() && session_.receivesTechCoreMotionState()) {
        const auto &state = session_.basicState();
        const auto &sample = state.techCoreMotionState;
        const auto issue = seatIdentityIssue();
        next.insert(QStringLiteral("freshness"), issue.isEmpty() ? status(sample) : issue);
        next.insert(QStringLiteral("attention"), !issue.isEmpty() || sample.stale);
        const auto *core = issue.isEmpty() ? fresh(sample) : nullptr;
        addCoreStatus(next, core);
        addStepRows(next, core);
        addOpponentLimit(next, core);
        const auto progress = session_.assemblyProgress();
        addDifficultyChecks(next, progress, core);
        addAssemblyProgress(next, progress, state);
        next.insert(QStringLiteral("protectionReview"), assemblyProtectionReview());
    }
    if (next == techCoreReading_) {
        return;
    }
    techCoreReading_ = std::move(next);
    emit techCoreReadingChanged();
}

QString ClientViewModel::launcherCondition() const
{
    const auto progress = session_.assemblyProgress();
    if (!progress) {
        return {};
    }
    const auto &check = progress->launcher;
    const auto level = !check.levelThree ? QStringLiteral("完成情况未知")
        : *check.levelThree ? QStringLiteral("已完成") : QStringLiteral("尚未完成");
    const auto moduleStatus = check.moduleStale ? QStringLiteral("已过期") : QStringLiteral("未收到");
    const auto permission = !check.permission ? moduleStatus
        : *check.permission ? QStringLiteral("已获得") : QStringLiteral("未获得");
    const auto speed = check.speedMonitor
        ? enumeration(check.speedMonitor, {QStringLiteral("离线"), QStringLiteral("在线"),
                                           QStringLiteral("安装不规范，视为离线")})
        : moduleStatus;
    auto text = QStringLiteral("42 mm 发射机构 · 三级装配%1，安装权限%2，测速模块%3。")
                    .arg(level, permission, speed);
    if (check.permissionMismatch()) {
        text += QStringLiteral("装配条件与实收权限不一致，请核对裁判系统。");
    }
    // §5.7.1 安装许可只说明可以安装。事件 16 未注明归属，不能替本机确认结果。
    text += check.installationNotice ? QStringLiteral("本局收到安装成功通知，归属未知。")
                                     : QStringLiteral("本局未收到安装成功通知。");
    return text + QStringLiteral("本机安装结果待确认。");
}

} // namespace rm27::presentation
