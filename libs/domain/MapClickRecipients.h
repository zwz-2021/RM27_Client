#pragma once

#include "MapClickCmd.h"
#include "RobotIdentity.h"

#include <cstdint>
#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace rm27::domain {

// §1.3.1 与 §2.2.18 只核对指定列表的格式和阵营。Broadcast 表示广播不适用指定列表检查。
enum class MapClickRecipientIssue {
    MissingScope, UnknownScope, Broadcast, MissingTeam, MissingList, EmptySelection,
    TooMany, InvalidSize, InvalidPadding, UnknownId, ReservedId, OtherTeam
};

using MapClickRecipientBytes = std::variant<std::string, MapClickRecipientIssue>;

namespace detail {
inline std::optional<MapClickRecipientIssue> mapClickIdProblem(Team team, std::uint32_t id)
{
    const auto identity = identifyRobot(id);
    if (!identity) {
        return MapClickRecipientIssue::UnknownId;
    }
    if (identity->role == RobotRole::Reserved) {
        return MapClickRecipientIssue::ReservedId;
    }
    if (identity->team != team) {
        return MapClickRecipientIssue::OtherTeam;
    }
    return std::nullopt;
}
} // namespace detail

// 保持选择顺序和重复项，成功返回带末尾补零的七字节，失败返回首个错误。
inline MapClickRecipientBytes makeMapClickRecipients(std::optional<Team> team,
                                                    const std::vector<std::uint32_t> &selected)
{
    using Issue = MapClickRecipientIssue;
    if (team != Team::Red && team != Team::Blue) {
        return Issue::MissingTeam;
    }
    if (selected.empty()) {
        return Issue::EmptySelection;
    }
    if (selected.size() > MapClickCmd::recipientBytes) {
        return Issue::TooMany;
    }

    std::string bytes;
    bytes.reserve(MapClickCmd::recipientBytes);
    for (const auto id : selected) {
        // 先校验完整编号再缩窄，避免把选手端 0x0101 截成机器人 1。
        if (const auto issue = detail::mapClickIdProblem(*team, id)) {
            return *issue;
        }
        bytes.push_back(static_cast<char>(id));
    }
    bytes.resize(MapClickCmd::recipientBytes, '\0');
    return bytes;
}

inline std::optional<MapClickRecipientIssue> mapClickRecipientProblem(const MapClickCmd &command,
                                                                     std::optional<Team> team)
{
    using Issue = MapClickRecipientIssue;
    switch (mapClickScope(command.is_send_all)) {
    case MarkerScope::Missing: return Issue::MissingScope;
    case MarkerScope::Unknown: return Issue::UnknownScope;
    case MarkerScope::WithoutSentry:
    case MarkerScope::WithSentry: return Issue::Broadcast;
    case MarkerScope::Designated: break;
    }
    if (team != Team::Red && team != Team::Blue) {
        return Issue::MissingTeam;
    }

    switch (mapClickLayout(command.robot_id)) {
    case RecipientLayout::Missing: return Issue::MissingList;
    case RecipientLayout::InvalidSize: return Issue::InvalidSize;
    case RecipientLayout::InvalidPadding: return Issue::InvalidPadding;
    case RecipientLayout::AllZero: return Issue::EmptySelection;
    case RecipientLayout::Padded:
    case RecipientLayout::Full: break;
    }
    for (const unsigned char id : *command.robot_id) {
        if (id == 0) {
            break;
        }
        if (const auto issue = detail::mapClickIdProblem(*team, id)) {
            return issue;
        }
    }
    return std::nullopt;
}

} // namespace rm27::domain
