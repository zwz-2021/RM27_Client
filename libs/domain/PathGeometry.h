#pragma once

#include "FieldData.h"
#include "FieldPoint.h"

#include <array>
#include <optional>
#include <variant>

namespace rm27::domain {

// §2.2.16 起点不占增量名额。重复点和零增量仍占原下标，不能截断或合并。
struct PathGeometry {
    FieldPoint start;
    std::array<FieldPoint, RobotPathPlanInfo::offsetCount> points;
};

enum class PathIssue { OffsetCount, OffsetX, OffsetY, MissingStart, StartOutside, PointOutside };

struct PathProblem {
    PathIssue issue;
    int index = -1; // 增量对从 0 开始编号。整列长度或起点错误用 -1。
};

// 仅长度与单轴增量范围决定报文是否合法，成功返回空。缺失起点或场外坐标仍可用于诊断。
std::optional<PathProblem> pathOffsetProblem(const RobotPathPlanInfo &sample);

// 按 P-004 返回米制坐标副本，失败时返回首个问题。调用方另存原始报文，不补点、不裁边。
std::variant<PathGeometry, PathProblem> restorePath(const RobotPathPlanInfo &sample);

} // namespace rm27::domain
