#include "ClientViewModel.h"

#include "DisplayText.h"
#include "MatchStatusText.h"
#include "domain/BaseDefense.h"
#include "domain/MatchClock.h"

#include <array>
#include <vector>

namespace rm27::presentation {

namespace {

QString outpostControlText(std::optional<std::uint32_t> code)
{
    using Control = domain::BaseDefense::Control;
    if (!code) {
        return missing;
    }
    const auto state = domain::BaseDefense::controlState(code);
    if (state) {
        switch (*state) {
        case Control::AlliedFull: return QStringLiteral("己方完全控制");
        case Control::AlliedTemporary: return QStringLiteral("己方临时控制");
        case Control::OpponentTemporary: return QStringLiteral("对方临时控制");
        case Control::OpponentFull: return QStringLiteral("对方完全控制");
        }
    }
    return QStringLiteral("未知值 %1").arg(*code);
}

QString defenseCheck(const domain::BaseDefense &entry)
{
    const auto expected = entry.expected();
    const auto reported = entry.reported();
    const auto control = outpostControlText(entry.control);
    QString defense = entry.status ? QStringLiteral("未知值 %1").arg(*entry.status) : missing;
    if (reported) {
        defense = *reported ? QStringLiteral("有") : QStringLiteral("无");
    }
    auto result = QStringLiteral("条件未知");
    if (expected && reported) {
        result = *reported == *expected ? QStringLiteral("与规则相符") : QStringLiteral("与规则不符，请核对同步");
    }
    return QStringLiteral("%1前哨阵地 %2 · %3基地 100% 防御增益 %4 · %5")
        .arg(entry.site == domain::Team::Red ? QStringLiteral("R ") : QStringLiteral("B "),
             control, entry.allied ? QStringLiteral("己方") : QStringLiteral("对方"), defense, result);
}

template<class T, std::size_t N>
QString formattedSlots(const std::vector<T> &values, const std::array<int, N> &ids)
{
    if (values.empty()) {
        return missing;
    }
    QStringList parts;
    for (std::size_t index = 0; index < values.size() && index < ids.size(); ++index) {
        parts.append(QStringLiteral("%1: %2").arg(ids[index]).arg(number(std::optional<T>(values[index]))));
    }
    return parts.join(QStringLiteral("  ·  "));
}

QString mechanismTimerText(const domain::MechanismTimer &timer)
{
    static const std::array<QString, 6> names{
        QStringLiteral("己方堡垒被对方激活"), QStringLiteral("对方堡垒被己方激活"),
        QStringLiteral("红方前哨阵地"), QStringLiteral("蓝方前哨阵地"),
        QStringLiteral("红方基地阵地"), QStringLiteral("蓝方基地阵地")
    };
    const auto name = timer.id >= 1 && timer.id <= names.size()
        ? names[timer.id - 1] : QStringLiteral("未知机制");
    const auto seconds = timer.seconds > 0
        ? QStringLiteral("+%1").arg(timer.seconds) : QString::number(timer.seconds);
    const auto row = QStringLiteral("%1 · %2　%3 秒").arg(timer.id).arg(name, seconds);

    // §2.2.6 只有四个阵地计时用正负号表示推进方，堡垒和未知机制保留原值。
    constexpr std::uint32_t firstPositionId = 3;
    constexpr std::uint32_t lastPositionId = 6;
    if (timer.id < firstPositionId || timer.id > lastPositionId) {
        return row;
    }
    if (timer.seconds == 0) {
        return row + QStringLiteral(" · 激活状态无变化");
    }
    return row + (timer.seconds > 0 ? QStringLiteral(" · 己方推进") : QStringLiteral(" · 对方推进"));
}

} // namespace

std::optional<SettlementText> settlementText(const domain::GameData &game)
{
    if (game.current_stage != domain::finalStage) {
        return std::nullopt;
    }
    // §2.2.3 胜者从 0（平局）起，结束原因从 1 起。不得用比分推导其中任一项。
    return SettlementText{
        enumeration(game.game_result, {QStringLiteral("平局"), QStringLiteral("红方胜"), QStringLiteral("蓝方胜")}),
        enumeration(game.end_reason,
                    {QStringLiteral("基地被摧毁"), QStringLiteral("控制度"),
                     QStringLiteral("全队总攻击伤害"), QStringLiteral("全队机器人总剩余血量"), QStringLiteral("平局"),
                     QStringLiteral("异常终止"), QStringLiteral("主裁判手动判定胜负")}, 1)
    };
}

QString ClientViewModel::gameText() const
{
    const auto *value = fresh(session_.basicState().game);
    if (!value) {
        return missing;
    }
    return enumeration(value->current_stage,
        {QStringLiteral("未开始"), QStringLiteral("准备阶段"), QStringLiteral("十五秒自检"),
         QStringLiteral("五秒倒计时"), QStringLiteral("比赛阶段"), QStringLiteral("结算阶段")});
}

QString ClientViewModel::gameSummary() const
{
    const auto &sample = session_.basicState().game;
    const auto *value = fresh(sample);
    if (!value) {
        return unavailable(sample);
    }
    QString summary = QStringLiteral("局号 %1 / %2  ·  比分 红 %3 : 蓝 %4\n"
                                     "剩余 %5 秒  ·  已过 %6 秒  ·  暂停 %7")
        .arg(number(value->current_round), number(value->total_rounds), number(value->red_score),
             number(value->blue_score), number(value->stage_countdown_sec),
             number(value->stage_elapsed_sec), number(value->is_paused));
    // 实收秒数有符号，不用本机时钟补齐。结算字段只在同包明确进入结算时显示。
    if (const auto settled = settlementText(*value)) {
        summary += QStringLiteral("\n结果 %1  ·  结束原因 %2").arg(settled->result, settled->reason);
    }
    return summary;
}

QString ClientViewModel::economyText() const
{
    const auto *value = fresh(session_.basicState().logistics);
    return value ? number(value->remaining_economy) : missing;
}

QString ClientViewModel::logisticsSummary() const
{
    const auto &sample = session_.basicState().logistics;
    const auto *value = fresh(sample);
    if (!value) {
        return unavailable(sample);
    }
    return QStringLiteral("累计经济 %1\n重装成功最高装配难度 %2  ·  雷达加密等级 %3")
        .arg(number(value->total_economy_obtained), number(value->tech_level), number(value->encryption_level));
}

QString ClientViewModel::unitsSummary() const
{
    const auto &sample = session_.basicState().units;
    const auto *value = fresh(sample);
    if (!value) {
        return unavailable(sample);
    }
    const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(session_.robotId()));
    if (!identity) {
        return QStringLiteral("配置身份未知，无法确定己敌数组归属。");
    }
    // P-002 前哨固定按红、蓝列示。血量和发弹量数组按当前席位判断己方。
    const bool blue = identity->team == domain::Team::Blue;
    // §2.2.4 的两个 shield 字段表示阵地控制方，不能按护盾数值显示。
    static const QStringList baseStates{
        QStringLiteral("有 100% 防御增益"),
        QStringLiteral("无 100% 防御增益，护甲未展开"),
        QStringLiteral("无 100% 防御增益，护甲展开")
    };
    return QStringList{
        QStringLiteral("己方基地 %1  ·  敌方基地 %2").arg(number(value->base_health), number(value->enemy_base_health)),
        QStringLiteral("己方基地状态 %1  ·  敌方基地状态 %2")
            .arg(enumeration(value->base_status, baseStates), enumeration(value->enemy_base_status, baseStates)),
        QStringLiteral("己方基地阵地 %1  ·  敌方基地阵地 %2")
            .arg(enumeration(value->base_shield, {QStringLiteral("己方完全控制"), QStringLiteral("对方临时控制")}, 1),
                 enumeration(value->enemy_base_shield, {QStringLiteral("对方完全控制"), QStringLiteral("己方临时控制")}, 1)),
        QStringLiteral("固定 R 前哨 %1  ·  固定 B 前哨 %2")
            .arg(number(value->outpost_R_health), number(value->outpost_B_health)),
        QStringLiteral("R 前哨阵地 %1  ·  B 前哨阵地 %2")
            .arg(outpostControlText(value->outpost_R_status),
                 outpostControlText(value->outpost_B_status)),
        QStringLiteral("机器人 ID: 血量（前四项己方，后四项敌方）"),
        formattedSlots(value->robot_health, domain::healthRobotIds(blue)),
        QStringLiteral("己方 ID: 剩余累计发弹量（重装、3 号、4 号、哨兵）"),
        formattedSlots(value->robot_bullets, domain::bulletRobotIds(blue)),
        QStringLiteral("累计总伤害 己 %1 / 敌 %2  ·  累计控制度 己 %3 / 敌 %4")
            .arg(number(value->total_damage_ally), number(value->total_damage_enemy),
                 number(value->total_CP_ally), number(value->total_CP_enemy))
    }.join(QLatin1Char('\n'));
}

QString ClientViewModel::mechanismStatusText() const
{
    const auto &state = session_.basicState();
    return robotSampleStatus(state, state.globalSpecialMechanism);
}

QString ClientViewModel::mechanismSummary() const
{
    const auto &state = session_.basicState();
    const auto *data = fresh(state.globalSpecialMechanism);
    if (!data || !fresh(state.robotStatic)) {
        return {};
    }
    if (data->timers.empty()) {
        return QStringLiteral("当前无生效机制");
    }

    QStringList rows;
    for (const auto &timer : data->timers) {
        rows.append(mechanismTimerText(timer));
    }
    return rows.join(u'\n');
}

QString ClientViewModel::baseDefenseText() const
{
    if (!commanderSeat() || !session_.draftGeneration()) {
        return {};
    }
    const auto *units = fresh(session_.basicState().units);
    if (!units || (!units->base_status && !units->enemy_base_status
                   && !units->outpost_R_status && !units->outpost_B_status)) {
        return {};
    }
    const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(session_.robotId()));
    if (!identity) {
        return {};
    }
    const auto own = identity->team;
    const auto opponent = own == domain::Team::Red ? domain::Team::Blue : domain::Team::Red;
    return defenseCheck(domain::BaseDefense::forSite(*units, own, own)) + QLatin1Char('\n')
        + defenseCheck(domain::BaseDefense::forSite(*units, own, opponent));
}

} // namespace rm27::presentation
