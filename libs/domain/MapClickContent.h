#pragma once

#include "BasicData.h"
#include "FieldBounds.h"
#include "MapClickCmd.h"

#include <cmath>
#include <optional>

namespace rm27::domain {

// §2.2.18. Check only the active draft fields. Preserve the other fields for
// diagnostics. Wire validity, recipients and send permission are separate.
enum class MapClickStyleIssue { MissingKind, UnknownKind, MissingIcon, InvalidIcon };
enum class MapClickTargetIssue {
    MissingType, UnknownType, MissingCoordinate, NonFiniteCoordinate, OutsideField,
    MissingTeam, MissingOpponent, UnknownOpponent, ReservedOpponent, OwnTeam
};

inline std::optional<MapClickStyleIssue> mapClickStyleProblem(const MapClickCmd &command)
{
    using Issue = MapClickStyleIssue;
    if (!command.mode) return Issue::MissingKind;
    switch (*command.mode) {
    case 1: case 2: case 3: return std::nullopt;
    case 4: break;
    default: return Issue::UnknownKind;
    }

    if (!command.ascii) return Issue::MissingIcon;
    const auto code = *command.ascii;
    if ((code >= 'C' && code <= 'L') || code == 'N' || code == 'O' || (code >= 'Q' && code <= 'Z'))
        return std::nullopt;
    return Issue::InvalidIcon;
}

inline std::optional<MapClickTargetIssue> mapClickTargetProblem(const MapClickCmd &command,
                                                               std::optional<Team> team)
{
    using Issue = MapClickTargetIssue;
    if (!command.type) return Issue::MissingType;
    switch (*command.type) {
    case 1:
        if (!command.map_x || !command.map_y) return Issue::MissingCoordinate;
        if (!std::isfinite(*command.map_x) || !std::isfinite(*command.map_y)) return Issue::NonFiniteCoordinate;
        if (!insideFieldMetres(*command.map_x, *command.map_y)) return Issue::OutsideField;
        return std::nullopt;
    case 2: break;
    default: return Issue::UnknownType;
    }

    if (team != Team::Red && team != Team::Blue) return Issue::MissingTeam;
    if (!command.enemy_id) return Issue::MissingOpponent;
    const auto opponent = identifyRobot(*command.enemy_id);
    if (!opponent) return Issue::UnknownOpponent;
    if (opponent->role == RobotRole::Reserved) return Issue::ReservedOpponent;
    if (opponent->team == *team) return Issue::OwnTeam;
    return std::nullopt;
}

} // namespace rm27::domain
