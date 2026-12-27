#pragma once

#include "FieldData.h"
#include "FieldPoint.h"
#include "RobotIdentity.h"

#include <array>
#include <optional>
#include <variant>

namespace rm27::domain {

enum class RadarHighlight { None, Highlighted, PositionOffline, Unknown };
enum class RadarPointState { InField, AmbiguousZero, OutsideField };

struct RadarTarget {
    RobotIdentity robot;
    RadarSingleRobotInfo raw;

    RadarHighlight highlight() const;

    // 仅把厘米换成米。绘制前还需查看 pointState()，不能把占位值画在原点。
    FieldPoint metres() const;
    RadarPointState pointState() const;
};

struct RadarReading {
    Team receiver;
    std::array<RadarTarget, RadarInfoToClient::robotCount> targets;
};

enum class RadarIssue { ReceiverTeam, EntryCount };

// §2.2.19 包内没有接收方和目标编号。须传入已匹配身份的阵营，缺失或项数不符不分配目标。
// 返回的八个目标持有本次原值的副本，不用前次坐标填缺。
std::variant<RadarReading, RadarIssue> readRadar(const RadarInfoToClient &sample, std::optional<Team> receiver);

} // namespace rm27::domain
