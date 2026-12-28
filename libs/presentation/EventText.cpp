#include "ClientViewModel.h"

#include "DisplayText.h"
#include "ReadingFields.h"

#include <algorithm>
#include <array>

namespace rm27::presentation {

namespace {

QString eventStatus(const domain::BasicState &state, bool received)
{
    if (received) {
        return QStringLiteral("已收到");
    }
    return fresh(state.robotStatic) ? QStringLiteral("未收到") : QStringLiteral("等待本机器人身份");
}

QString eliminationText(const domain::Elimination &elimination)
{
    const auto name = [](const domain::RobotIdentity &robot) {
        const auto team = robot.team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
        return QStringLiteral("%1%2（%3）").arg(team, roleName(robot.role)).arg(robot.id);
    };
    return QStringLiteral("%1淘汰%2").arg(name(elimination.winner), name(elimination.victim));
}

QString assemblyResultText(domain::AssemblyResult result)
{
    return QStringLiteral("装配结果 · ") + assemblyResultDescription(result);
}

QString moduleInstalledText()
{
    return QStringLiteral("重装机器人成功安装模块化 42 mm 发射机构");
}

QString heavyBufferText()
{
    return QStringLiteral("重装战亡临时激活，进入强制退出缓冲期");
}

QString positionEventSummary(const domain::EventData &event)
{
    const auto control = event.positionControl();
    if (!control) {
        return {};
    }
    static const std::array<QString, 4> positions{
        QStringLiteral("红方前哨阵地"), QStringLiteral("蓝方前哨阵地"),
        QStringLiteral("红方基地阵地"), QStringLiteral("蓝方基地阵地")};
    const auto description = [](domain::PositionControl state) {
        using Control = domain::PositionControl;
        switch (state) {
        case Control::RedTemporary: return QStringLiteral("红方临时控制");
        case Control::RedFull: return QStringLiteral("红方完全控制");
        case Control::BlueTemporary: return QStringLiteral("蓝方临时控制");
        case Control::BlueFull: return QStringLiteral("蓝方完全控制");
        }
        return QString{};
    };
    // §2.2.7 四种阵地按红前哨、蓝前哨、红基地、蓝基地连续编号。
    constexpr auto firstId = static_cast<std::int32_t>(domain::EventKind::RedOutpostControl);
    const auto index = static_cast<std::size_t>(*event.event_id - firstId);
    return QStringLiteral("%1 · %2").arg(positions.at(index), description(*control));
}

QString destroyedOutpostText(domain::Team team)
{
    return team == domain::Team::Red ? QStringLiteral("红方前哨站被摧毁") : QStringLiteral("蓝方前哨站被摧毁");
}

QString stoppedOutpostText(int receiverId)
{
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(receiverId));
    if (!receiver) {
        return QStringLiteral("对方前哨站停转");
    }
    return receiver->team == domain::Team::Red ? QStringLiteral("蓝方前哨站停转") : QStringLiteral("红方前哨站停转");
}

QString dartHitText(const domain::DartHit &hit)
{
    const auto target = dartTargetLabels().value(static_cast<int>(hit.target));
    const auto team = hit.team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
    return QStringLiteral("%1飞镖命中 · %2").arg(team, target);
}

QString dartGateText(int receiverId)
{
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(receiverId));
    if (!receiver) {
        return QStringLiteral("对方飞镖闸门开启");
    }
    return receiver->team == domain::Team::Red ? QStringLiteral("对方飞镖闸门开启（蓝方）")
                                               : QStringLiteral("对方飞镖闸门开启（红方）");
}

QString baseAttackedText(int receiverId)
{
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(receiverId));
    if (!receiver) {
        return QStringLiteral("己方基地遭到攻击");
    }
    return receiver->team == domain::Team::Red ? QStringLiteral("己方基地遭到攻击（红方）")
                                               : QStringLiteral("己方基地遭到攻击（蓝方）");
}

QString baseArmorText(int receiverId)
{
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(receiverId));
    if (!receiver) {
        return QStringLiteral("对方基地护甲展开");
    }
    return receiver->team == domain::Team::Red ? QStringLiteral("蓝方基地护甲展开") : QStringLiteral("红方基地护甲展开");
}

QString activatedRuneText(domain::RuneSize rune)
{
    return rune == domain::RuneSize::Small ? QStringLiteral("小能量机关已激活") : QStringLiteral("大能量机关已激活");
}

QString largeRuneResultText(const domain::LargeRuneResult &result)
{
    // 环数是校验过的十进制串。只截短预览，实收精度和原串保持不变。
    constexpr std::size_t previewDigits = 96;
    const auto &rings = result.averageRings;
    auto display = QString::fromLatin1(rings.data(), static_cast<qsizetype>(std::min(rings.size(), previewDigits)));
    if (rings.size() > previewDigits) {
        display += QStringLiteral("…");
    }
    return QStringLiteral("激活灯臂数 %1 · 平均环数 %2").arg(result.activatedArms).arg(display);
}

QString eventDescription(const domain::EventData &event, int receiverId)
{
    if (const auto elimination = event.elimination()) {
        return eliminationText(*elimination);
    }
    if (const auto assembly = event.assemblyResult()) {
        return assemblyResultText(*assembly);
    }
    if (event.isHeavyBufferEntry()) {
        return heavyBufferText();
    }
    if (event.isModularLauncherInstalled()) {
        return moduleInstalledText();
    }
    if (const auto team = event.destroyedOutpostTeam()) {
        return destroyedOutpostText(*team);
    }
    if (const auto hit = event.dartHit()) {
        return dartHitText(*hit);
    }
    if (event.isOpponentDartGateOpened()) {
        return dartGateText(receiverId);
    }
    if (event.isOwnBaseAttacked()) {
        return baseAttackedText(receiverId);
    }
    if (event.isOpponentOutpostStop()) {
        return stoppedOutpostText(receiverId);
    }
    if (event.isOpponentBaseArmorOpen()) {
        return baseArmorText(receiverId);
    }
    if (const auto result = event.largeRuneResult()) {
        return largeRuneResultText(*result);
    }
    if (const auto rune = event.activatedRune()) {
        return activatedRuneText(*rune);
    }
    return positionEventSummary(event);
}

QVariantMap eventFields(const domain::EventData &event, int receiverId, std::uint32_t sequence)
{
    QVariantMap fields{
        {QStringLiteral("sequence"), sequence},
        {QStringLiteral("eventId"), event.event_id.value_or(0)},
        {QStringLiteral("text"), eventDescription(event, receiverId)}
    };
    if (event.param) {
        fields.insert(QStringLiteral("param"), QString::fromStdString(*event.param));
    }
    return fields;
}

} // namespace

QVariantMap ClientViewModel::eventReading() const
{
    const auto &state = session_.basicState();
    const int receiverId = session_.robotId();
    QVariantMap byId;
    for (const auto &[kind, last] : state.latestEvents) {
        auto fields = eventFields(last.report, receiverId, last.sequence);
        fields.insert(QStringLiteral("receivedAtMs"), static_cast<qlonglong>(last.receivedAtMs));
        byId.insert(QString::number(static_cast<int>(kind)), fields);
    }

    QVariantList history;
    auto sequence = state.eventCount - static_cast<std::uint32_t>(state.eventHistory.size());
    for (const auto &event : state.eventHistory) {
        history.append(eventFields(event, receiverId, ++sequence));
    }
    return {
        {QStringLiteral("count"), state.eventCount},
        {QStringLiteral("byId"), byId},
        {QStringLiteral("history"), history}
    };
}

QVariantMap ClientViewModel::penaltyReading() const
{
    const auto &state = session_.basicState();
    auto result = readingFields(state.penaltyInfo, [](QVariantMap &fields, const auto &report) {
        addField(fields, QStringLiteral("penaltyType"), report.penalty_type);
        addField(fields, QStringLiteral("penaltyEffectSec"), report.penalty_effect_sec);
        addField(fields, QStringLiteral("totalPenaltyNum"), report.total_penalty_num);
    });
    result.insert(QStringLiteral("sequence"), state.penaltySequence);
    return result;
}

QString ClientViewModel::penaltyStatusText() const
{
    const auto &state = session_.basicState();
    const auto &penalty = state.penaltyInfo.value;
    if (!penalty) {
        return eventStatus(state, false);
    }

    // §2.2.15 只显示实收类型。判罚时长和数量不作为复活或遮挡计时器。
    static const QStringList names{
        QStringLiteral("黄牌"), QStringLiteral("双方黄牌"), QStringLiteral("红牌"),
        QStringLiteral("超功率"), QStringLiteral("超热"), QStringLiteral("超射速")};
    return enumeration(penalty->penalty_type, names, 1);
}

QString ClientViewModel::penaltySummary() const
{
    const auto &penalty = session_.basicState().penaltyInfo.value;
    if (!penalty) {
        return {};
    }

    const auto duration = penalty->penalty_effect_sec
        ? QStringLiteral("%1 秒").arg(*penalty->penalty_effect_sec) : QStringLiteral("—");
    return QStringLiteral("效果时长 %1 · 当前判罚数量 %2")
        .arg(duration, number(penalty->total_penalty_num));
}

QString ClientViewModel::eliminationEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastElimination.has_value());
}

QString ClientViewModel::eliminationEventSummary() const
{
    const auto &last = session_.basicState().lastElimination;
    return last ? eliminationText(*last) : QString{};
}

QString ClientViewModel::assemblyResultEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastAssemblyResult.has_value());
}

QString ClientViewModel::assemblyResultEventSummary() const
{
    const auto result = session_.basicState().lastAssemblyResult;
    return result ? assemblyResultText(*result) : QString{};
}

QString ClientViewModel::moduleInstalledEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedModularLauncherInstalled);
}

QString ClientViewModel::moduleInstalledEventSummary() const
{
    return session_.basicState().receivedModularLauncherInstalled ? moduleInstalledText() : QString{};
}

QString ClientViewModel::heavyBufferEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedHeavyBufferEntry);
}

QString ClientViewModel::heavyBufferEventSummary() const
{
    return session_.basicState().receivedHeavyBufferEntry ? heavyBufferText() : QString{};
}

QString ClientViewModel::destroyedOutpostEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastDestroyedOutpost.has_value());
}

QString ClientViewModel::destroyedOutpostEventSummary() const
{
    const auto team = session_.basicState().lastDestroyedOutpost;
    return team ? destroyedOutpostText(*team) : QString{};
}

QString ClientViewModel::stoppedOutpostEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedOpponentOutpostStop);
}

QString ClientViewModel::stoppedOutpostEventSummary() const
{
    return session_.basicState().receivedOpponentOutpostStop ? stoppedOutpostText(session_.robotId()) : QString{};
}

QString ClientViewModel::dartHitEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastDartHit.has_value());
}

QString ClientViewModel::dartHitEventSummary() const
{
    const auto &hit = session_.basicState().lastDartHit;
    return hit ? dartHitText(*hit) : QString{};
}

QString ClientViewModel::dartGateEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedOpponentDartGateOpened);
}

QString ClientViewModel::dartGateEventSummary() const
{
    return session_.basicState().receivedOpponentDartGateOpened ? dartGateText(session_.robotId()) : QString{};
}

QString ClientViewModel::baseAttackedEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedOwnBaseAttacked);
}

QString ClientViewModel::baseAttackedEventSummary() const
{
    return session_.basicState().receivedOwnBaseAttacked ? baseAttackedText(session_.robotId()) : QString{};
}

QString ClientViewModel::baseArmorEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedOpponentBaseArmorOpen);
}

QString ClientViewModel::baseArmorEventSummary() const
{
    return session_.basicState().receivedOpponentBaseArmorOpen ? baseArmorText(session_.robotId()) : QString{};
}

QString ClientViewModel::operatorEventHistory() const
{
    if ((!heavySeat() && !commanderSeat()) || !session_.draftGeneration()
        || session_.basicState().eventHistory.empty()) {
        return {};
    }
    return eventHistorySummary();
}

QString ClientViewModel::eventHistorySummary() const
{
    const auto &state = session_.basicState();
    if (state.eventHistory.empty()) {
        return eventStatus(state, false);
    }
    // 最近五条只含有效事件，按实收次序显示。相同参数可能是两次独立通知。
    QStringList rows;
    for (const auto &event : state.eventHistory) {
        rows.append(eventDescription(event, session_.robotId()));
    }
    return rows.join(u'\n');
}

QString ClientViewModel::outpostEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastOutpostEvent.has_value());
}

QString ClientViewModel::outpostEventSummary() const
{
    const auto &event = session_.basicState().lastOutpostEvent;
    return event ? positionEventSummary(*event) : QString{};
}

QString ClientViewModel::baseEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastBaseEvent.has_value());
}

QString ClientViewModel::baseEventSummary() const
{
    const auto &event = session_.basicState().lastBaseEvent;
    return event ? positionEventSummary(*event) : QString{};
}

QString ClientViewModel::runeEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastActivatedRune.has_value());
}

QString ClientViewModel::runeEventSummary() const
{
    const auto &rune = session_.basicState().lastActivatedRune;
    return rune ? activatedRuneText(*rune) : QString{};
}

QString ClientViewModel::runeResultEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastLargeRuneResult.has_value());
}

QString ClientViewModel::runeResultEventSummary() const
{
    const auto &result = session_.basicState().lastLargeRuneResult;
    return result ? largeRuneResultText(*result) : QString{};
}

} // namespace rm27::presentation
