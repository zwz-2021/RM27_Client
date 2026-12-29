#include "ClientViewModel.h"

#include "MatchStatusText.h"
#include "ReadingFields.h"
#include "domain/BaseLogistics.h"
#include "domain/MatchClock.h"
#include "domain/MatchData.h"

namespace rm27::presentation {

namespace {

// phase 是展示用的稳定名称。阶段缺失不写入，未知值保留在 currentStage 中。
QString phaseName(std::uint32_t stage)
{
    switch (stage) {
    case domain::beforeMatchStage: return QStringLiteral("waiting");
    case domain::preparationStage: return QStringLiteral("preparation");
    case domain::selfCheckStage: return QStringLiteral("selfCheck");
    case domain::countdownStage: return QStringLiteral("countdown");
    case domain::competitionStage: return QStringLiteral("competition");
    case domain::finalStage: return QStringLiteral("settlement");
    default: return QStringLiteral("unknown");
    }
}

template<class T, std::size_t N>
QVariantList robotValues(const std::vector<T> &values, const std::array<int, N> &ids)
{
    QVariantList rows;
    for (std::size_t index = 0; index < values.size() && index < ids.size(); ++index) {
        rows.append(QVariantMap{
            {QStringLiteral("robotId"), ids[index]},
            {QStringLiteral("value"), values[index]}
        });
    }
    return rows;
}

void writeStructures(QVariantMap &fields, const domain::GlobalUnitData &units)
{
    // 基地按接收方解释。前哨的 R、B 是固定场地位置，蓝方也不互换。
    addField(fields, QStringLiteral("baseHealth"), units.base_health);
    addField(fields, QStringLiteral("baseStatus"), units.base_status);
    addField(fields, QStringLiteral("baseShield"), units.base_shield);
    addField(fields, QStringLiteral("enemyBaseHealth"), units.enemy_base_health);
    addField(fields, QStringLiteral("enemyBaseStatus"), units.enemy_base_status);
    addField(fields, QStringLiteral("enemyBaseShield"), units.enemy_base_shield);
    addField(fields, QStringLiteral("redOutpostHealth"), units.outpost_R_health);
    addField(fields, QStringLiteral("redOutpostStatus"), units.outpost_R_status);
    addField(fields, QStringLiteral("blueOutpostHealth"), units.outpost_B_health);
    addField(fields, QStringLiteral("blueOutpostStatus"), units.outpost_B_status);
}

} // namespace

QVariantMap ClientViewModel::gameReading() const
{
    return readingFields(session_.basicState().game, [](QVariantMap &fields, const auto &game) {
        addField(fields, QStringLiteral("currentRound"), game.current_round);
        addField(fields, QStringLiteral("totalRounds"), game.total_rounds);
        addField(fields, QStringLiteral("redScore"), game.red_score);
        addField(fields, QStringLiteral("blueScore"), game.blue_score);
        addField(fields, QStringLiteral("currentStage"), game.current_stage);
        if (game.current_stage) {
            fields.insert(QStringLiteral("phase"), phaseName(*game.current_stage));
        }
        addField(fields, QStringLiteral("stageCountdownSec"), game.stage_countdown_sec);
        addField(fields, QStringLiteral("stageElapsedSec"), game.stage_elapsed_sec);
        addField(fields, QStringLiteral("isPaused"), game.is_paused);
        addField(fields, QStringLiteral("gameResult"), game.game_result);
        addField(fields, QStringLiteral("endReason"), game.end_reason);
        if (const auto settled = settlementText(game)) {
            if (game.game_result) {
                fields.insert(QStringLiteral("resultText"), settled->result);
            }
            if (game.end_reason) {
                fields.insert(QStringLiteral("endReasonText"), settled->reason);
            }
        }
    });
}

QVariantMap ClientViewModel::unitsReading() const
{
    return readingFields(session_.basicState().units, [this](QVariantMap &fields, const auto &units) {
        writeStructures(fields, units);
        fields.insert(QStringLiteral("baseFullHealth"), domain::BaseLogistics::fullHealth);
        addField(fields, QStringLiteral("totalDamageAlly"), units.total_damage_ally);
        addField(fields, QStringLiteral("totalDamageEnemy"), units.total_damage_enemy);
        addField(fields, QStringLiteral("totalCpAlly"), units.total_CP_ally);
        addField(fields, QStringLiteral("totalCpEnemy"), units.total_CP_enemy);

        // 按 P-002 当前名单配对，不能用己方弹量数组补单台动态读数。
        const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(session_.robotId()));
        if (identity) {
            const bool blue = identity->team == domain::Team::Blue;
            fields.insert(QStringLiteral("alliedBlue"), blue);
            fields.insert(QStringLiteral("robotHealth"),
                          robotValues(units.robot_health, domain::healthRobotIds(blue)));
            fields.insert(QStringLiteral("robotBullets"),
                          robotValues(units.robot_bullets, domain::bulletRobotIds(blue)));
        }
    });
}

QVariantMap ClientViewModel::logisticsReading() const
{
    return readingFields(session_.basicState().logistics, [](QVariantMap &fields, const auto &logistics) {
        addField(fields, QStringLiteral("remainingEconomy"), logistics.remaining_economy);
        addField(fields, QStringLiteral("totalEconomyObtained"), logistics.total_economy_obtained);
        addField(fields, QStringLiteral("techLevel"), logistics.tech_level);
        addField(fields, QStringLiteral("encryptionLevel"), logistics.encryption_level);
    });
}

QVariantMap ClientViewModel::mechanismReading() const
{
    return readingFields(session_.basicState().globalSpecialMechanism, [](QVariantMap &fields, const auto &report) {
        // §2.2.6 重复编号仍是两条记录。保留带方向的秒数，不从接收时刻自行倒计时。
        QVariantList timers;
        for (const auto &timer : report.timers) {
            timers.append(QVariantMap{
                {QStringLiteral("id"), timer.id},
                {QStringLiteral("seconds"), timer.seconds}
            });
        }
        fields.insert(QStringLiteral("timers"), timers);
    });
}

} // namespace rm27::presentation
