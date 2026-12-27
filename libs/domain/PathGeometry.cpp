#include "PathGeometry.h"

namespace rm27::domain {
namespace {

bool validOffset(std::int32_t offsetDm)
{
    return offsetDm >= RobotPathPlanInfo::minOffsetDm && offsetDm <= RobotPathPlanInfo::maxOffsetDm;
}

FieldPoint pointFromDecimetres(std::int64_t xDm, std::int64_t yDm)
{
    constexpr double decimetresPerMetre = 10.0;
    return {xDm / decimetresPerMetre, yDm / decimetresPerMetre};
}

} // namespace

std::optional<PathProblem> pathOffsetProblem(const RobotPathPlanInfo &sample)
{
    constexpr int count = RobotPathPlanInfo::offsetCount;
    if (sample.offset_x.size() != count || sample.offset_y.size() != count) {
        return PathProblem{PathIssue::OffsetCount};
    }
    for (int index = 0; index < count; ++index) {
        if (!validOffset(sample.offset_x[index])) {
            return PathProblem{PathIssue::OffsetX, index};
        }
        if (!validOffset(sample.offset_y[index])) {
            return PathProblem{PathIssue::OffsetY, index};
        }
    }
    return std::nullopt;
}

std::variant<PathGeometry, PathProblem> restorePath(const RobotPathPlanInfo &sample)
{
    if (const auto problem = pathOffsetProblem(sample)) {
        return *problem;
    }
    if (!sample.start_pos_x || !sample.start_pos_y) {
        return PathProblem{PathIssue::MissingStart};
    }

    // 起点无符号，先扩展再加有符号增量。MQTT 每一对都相对起点，不采用串口的逐点累加。
    const std::int64_t startXDm = *sample.start_pos_x;
    const std::int64_t startYDm = *sample.start_pos_y;
    PathGeometry path;
    path.start = pointFromDecimetres(startXDm, startYDm);
    if (!path.start.insideField()) {
        return PathProblem{PathIssue::StartOutside};
    }

    for (int index = 0; index < RobotPathPlanInfo::offsetCount; ++index) {
        const auto point = pointFromDecimetres(startXDm + sample.offset_x[index],
                                               startYDm + sample.offset_y[index]);
        if (!point.insideField()) {
            return PathProblem{PathIssue::PointOutside, index};
        }
        path.points[index] = point;
    }
    return path;
}

} // namespace rm27::domain
