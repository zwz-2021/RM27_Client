#pragma once

#include "BasicData.h"
#include "MapClickCmd.h"

#include <cstdint>
#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace rm27::domain {

// §1.3.1 and §2.2.18. Only check the designated list's shape and team.
// An Appendix 2 identity alone says nothing about routing or permission.
enum class MapClickRecipientIssue {
    MissingScope, UnknownScope, Broadcast, MissingTeam, MissingList, EmptySelection,
    TooMany, InvalidSize, InvalidPadding, UnknownId, ReservedId, OtherTeam
};

using MapClickRecipientBytes = std::variant<std::string, MapClickRecipientIssue>;

namespace detail {
inline std::optional<MapClickRecipientIssue> mapClickIdProblem(Team team, std::uint32_t id)
{
    const auto identity = identifyRobot(id);
    if (!identity) return MapClickRecipientIssue::UnknownId;
    if (identity->role == RobotRole::Reserved) return MapClickRecipientIssue::ReservedId;
    if (identity->team != team) return MapClickRecipientIssue::OtherTeam;
    return std::nullopt;
}
} // namespace detail

inline MapClickRecipientBytes makeMapClickRecipients(std::optional<Team> team,
                                                    const std::vector<std::uint32_t> &selected)
{
    using Issue = MapClickRecipientIssue;
    if (team != Team::Red && team != Team::Blue) return Issue::MissingTeam;
    if (selected.empty()) return Issue::EmptySelection;
    if (selected.size() > MapClickCmd::recipientBytes) return Issue::TooMany;

    std::string bytes;
    for (const auto id : selected) {
        // Check before narrowing. In particular, client ID 0x0101 is not robot 1.
        if (const auto issue = detail::mapClickIdProblem(*team, id)) return *issue;
        bytes.push_back(static_cast<char>(id));
    }
    bytes.resize(MapClickCmd::recipientBytes, '\0');
    return bytes;
}

inline std::optional<MapClickRecipientIssue> mapClickRecipientProblem(const MapClickCmd &command,
                                                                     std::optional<Team> team)
{
    using Issue = MapClickRecipientIssue;
    if (!command.is_send_all) return Issue::MissingScope;
    switch (*command.is_send_all) {
    case 0: break;
    case 1: case 2: return Issue::Broadcast;
    default: return Issue::UnknownScope;
    }
    if (team != Team::Red && team != Team::Blue) return Issue::MissingTeam;
    if (!command.robot_id) return Issue::MissingList;
    const auto &bytes = *command.robot_id;
    if (bytes.size() != MapClickCmd::recipientBytes) return Issue::InvalidSize;

    const auto padding = bytes.find('\0');
    if (padding != std::string::npos && bytes.find_first_not_of('\0', padding) != std::string::npos)
        return Issue::InvalidPadding;
    if (padding == 0) return Issue::EmptySelection;
    for (const char byte : bytes) {
        if (byte == 0) break;
        if (const auto issue = detail::mapClickIdProblem(*team, static_cast<unsigned char>(byte))) return issue;
    }
    return std::nullopt;
}

} // namespace rm27::domain
