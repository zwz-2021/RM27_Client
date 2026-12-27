#pragma once

#include "domain/BasicState.h"

#include <QPointF>
#include <QVariantList>
#include <QVariantMap>

namespace rm27::presentation {

// 在界面线程转换当前会话样本。返回值独立持有，切席时由视图统一替换。
// 表格可说明不可落图原因。点位以米为单位，不从缺失或失效数据补点。
QVariantList fieldRadarReadout(const domain::BasicSample<domain::RadarReading> &sample);
QVariantMap fieldMapClickReadout(const domain::BasicSample<domain::MapClickReading> &sample);
QVariantMap fieldPathReadout(const domain::BasicSample<domain::PathReading> &sample);
QList<QPointF> pathCoordinates(const domain::BasicSample<domain::PathReading> &sample);

} // namespace rm27::presentation
