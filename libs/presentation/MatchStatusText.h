#pragma once

#include "domain/MatchData.h"

#include <QString>

#include <optional>

namespace rm27::presentation {

struct SettlementText {
    QString result;
    QString reason;
};

// 仅解释同一份结算报文。调用方负责过滤过期样本，缺字段显示占位，未知编号原样保留。
std::optional<SettlementText> settlementText(const domain::GameData &game);

} // namespace rm27::presentation
