#pragma once

#include "FieldData.h"
#include "FieldPoint.h"
#include "MapClickRules.h"

#include <variant>

namespace rm27::domain {

// 进入会话前只拒绝长度错误和非有限坐标。异常补零、未知码和有限的场外点仍可诊断。
enum class MarkerDataIssue { RecipientSize, NonFiniteCoordinate };
std::optional<MarkerDataIssue> mapClickProblem(const MapClickInfo &sample);

// §2.2.17 只解释本次同步。持有原始报文副本，不借用上一条标记的字段。
struct MapClickReading {
    MapClickInfo raw;

    MarkerScope scope() const;
    RecipientLayout recipientLayout() const;
    MarkerKind kind() const;
    MarkerMode markerMode() const;
    std::optional<char> customIcon() const;
    std::optional<std::uint32_t> opponentId() const;
    std::variant<FieldPoint, MarkerPointIssue> mapPoint() const;
};

} // namespace rm27::domain
