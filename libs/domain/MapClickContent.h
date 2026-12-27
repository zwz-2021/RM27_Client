#pragma once

#include "MapClickCmd.h"
#include "RobotIdentity.h"

namespace rm27::domain {

// §2.2.18 草稿只核对当前选中的字段，其余原值留作诊断。空结果表示内容通过，不代表允许发送。
enum class MapClickStyleIssue { MissingKind, UnknownKind, MissingIcon, InvalidIcon };
enum class MapClickTargetIssue {
    MissingType, UnknownType, MissingCoordinate, NonFiniteCoordinate, OutsideField,
    MissingTeam, MissingOpponent, UnknownOpponent, ReservedOpponent, OwnTeam
};

inline std::optional<MapClickStyleIssue> mapClickStyleProblem(const MapClickCmd &command)
{
    using Issue = MapClickStyleIssue;
    switch (mapClickKind(command.mode)) {
    case MarkerKind::Missing: return Issue::MissingKind;
    case MarkerKind::Unknown: return Issue::UnknownKind;
    case MarkerKind::Attack:
    case MarkerKind::Defense:
    case MarkerKind::Alert:
        return std::nullopt;
    case MarkerKind::Custom:
        if (!command.ascii) {
            return Issue::MissingIcon;
        }
        if (!mapClickIcon(*command.ascii)) {
            return Issue::InvalidIcon;
        }
        return std::nullopt;
    }
    return Issue::UnknownKind;
}

inline std::optional<MapClickTargetIssue> mapClickOpponentProblem(std::optional<std::uint32_t> enemyId,
                                                                 std::optional<Team> team)
{
    using Issue = MapClickTargetIssue;
    if (team != Team::Red && team != Team::Blue) {
        return Issue::MissingTeam;
    }
    if (!enemyId) {
        return Issue::MissingOpponent;
    }
    const auto opponent = identifyRobot(*enemyId);
    if (!opponent) {
        return Issue::UnknownOpponent;
    }
    if (opponent->role == RobotRole::Reserved) {
        return Issue::ReservedOpponent;
    }
    if (opponent->team == *team) {
        return Issue::OwnTeam;
    }
    return std::nullopt;
}

inline std::optional<MapClickTargetIssue> mapClickTargetProblem(const MapClickCmd &command,
                                                               std::optional<Team> team)
{
    using Issue = MapClickTargetIssue;
    switch (mapClickMode(command.type)) {
    case MarkerMode::Missing: return Issue::MissingType;
    case MarkerMode::Unknown: return Issue::UnknownType;
    case MarkerMode::Opponent: return mapClickOpponentProblem(command.enemy_id, team);
    case MarkerMode::Map: break;
    }

    const auto issue = mapClickPointIssue(command.map_x, command.map_y);
    if (!issue) {
        return std::nullopt;
    }
    switch (*issue) {
    case MarkerPointIssue::MissingCoordinate: return Issue::MissingCoordinate;
    case MarkerPointIssue::NonFinite: return Issue::NonFiniteCoordinate;
    case MarkerPointIssue::OutsideField: return Issue::OutsideField;
    case MarkerPointIssue::NotMap: return Issue::UnknownType;
    }
    return Issue::UnknownType;
}

} // namespace rm27::domain
