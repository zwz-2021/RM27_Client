#pragma once

#include "domain/BasicState.h"
#include "domain/MapClickCmd.h"

#include <QPointF>
#include <QVariantList>
#include <QVariantMap>

namespace rm27::presentation {

// 在界面线程转换当前会话样本。返回值独立持有，切席时由视图统一替换。
// 表格可说明不可落图原因。点位以米为单位，不从缺失或失效数据补点。
QVariantList fieldRadarReadout(const domain::BasicSample<domain::RadarReading> &sample);
// 保留原字节及顺序，供格式诊断与正式上行摘要复用。
QString mapRecipientHex(const std::string &bytes);
// 传入已经通过会话核对的上行标记，按实际字段列出十进制编号和线上七字节。
QVariantMap mapClickParameters(const domain::MapClickCmd &mark);
QVariantMap fieldMapClickReadout(const domain::BasicSample<domain::MapClickReading> &sample);
QVariantMap fieldPathReadout(const domain::BasicSample<domain::PathReading> &sample);
QList<QPointF> pathCoordinates(const domain::BasicSample<domain::PathReading> &sample);

} // namespace rm27::presentation
