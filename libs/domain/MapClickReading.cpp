#include "MapClickReading.h"

#include <cmath>

namespace rm27::domain {

std::optional<MarkerDataIssue> mapClickProblem(const MapClickInfo &sample)
{
    if (mapClickLayout(sample.robot_id) == RecipientLayout::InvalidSize) {
        return MarkerDataIssue::RecipientSize;
    }
    if ((sample.map_x && !std::isfinite(*sample.map_x)) || (sample.map_y && !std::isfinite(*sample.map_y))) {
        return MarkerDataIssue::NonFiniteCoordinate;
    }
    return std::nullopt;
}

MarkerScope MapClickReading::scope() const
{
    return mapClickScope(raw.is_send_all);
}

RecipientLayout MapClickReading::recipientLayout() const
{
    return mapClickLayout(raw.robot_id);
}

MarkerKind MapClickReading::kind() const
{
    return mapClickKind(raw.mode);
}

MarkerMode MapClickReading::markerMode() const
{
    return mapClickMode(raw.type);
}

std::optional<char> MapClickReading::customIcon() const
{
    if (kind() != MarkerKind::Custom || !raw.ascii) {
        return std::nullopt;
    }
    return mapClickIcon(*raw.ascii);
}

std::optional<std::uint32_t> MapClickReading::opponentId() const
{
    return markerMode() == MarkerMode::Opponent ? raw.enemy_id : std::nullopt;
}

std::variant<FieldPoint, MarkerPointIssue> MapClickReading::mapPoint() const
{
    if (markerMode() != MarkerMode::Map) {
        return MarkerPointIssue::NotMap;
    }
    if (const auto issue = mapClickPointIssue(raw.map_x, raw.map_y)) {
        return *issue;
    }
    return FieldPoint{*raw.map_x, *raw.map_y};
}

} // namespace rm27::domain
