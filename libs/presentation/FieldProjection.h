#pragma once

#include "domain/RobotIdentity.h"

#include <QRectF>

#include <optional>

namespace rm27::presentation {

// P-004 只保存地图矩形和观察阵营。可按值复制，窗口尺寸或阵营变化时重新 fit。
class FieldProjection final {
public:
    // 视口与返回的矩形都使用局部 Qt 逻辑像素。无效尺寸或未知阵营返回空。
    static std::optional<FieldProjection> fit(QSizeF viewportPixels, domain::Team team);

    QRectF rect() const
    {
        return rect_;
    }

    // 两方共用场地米制坐标。边界可用，场外点、留白和非有限值返回空。
    std::optional<QPointF> toScreen(QPointF metres) const;
    std::optional<QPointF> toField(QPointF screenPixels) const;

    // 原图标朝上。有限 yaw 转为 QML 顺时针角度，范围 [0, 360)，否则返回空。
    std::optional<double> rotationDegrees(double yawDegrees) const;

private:
    FieldProjection(QRectF rect, domain::Team team);
    QPointF orientNormalized(QPointF point) const;

    QRectF rect_;
    domain::Team team_;
};

} // namespace rm27::presentation
