#pragma once

#include "domain/SentryControlMode.h"

#include <QString>
#include <QVariantMap>

namespace rm27::presentation {

// 赛前选择和干预确认共用 UI 键。空串或无法识别的输入一律按未核实处理。
domain::SentryControlMode parseSentryMode(const QString &key);
QString sentryModeKey(domain::SentryControlMode mode);
QString sentryModeLabel(domain::SentryControlMode mode);
QVariantMap sentryModeFields(const domain::SentryModeReport &report);

} // namespace rm27::presentation
