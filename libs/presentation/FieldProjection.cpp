#include "FieldProjection.h"

#include "domain/FieldBounds.h"

#include <algorithm>
#include <cmath>

namespace rm27::presentation {
namespace {

using domain::fieldHeightMetres;
using domain::fieldWidthMetres;

bool finitePoint(QPointF point)
{
    return std::isfinite(point.x()) && std::isfinite(point.y());
}

} // namespace

FieldProjection::FieldProjection(QRectF rect, domain::Team team)
    : rect_(rect), team_(team)
{
}

std::optional<FieldProjection> FieldProjection::fit(QSizeF viewportPixels, domain::Team team)
{
    const auto width = viewportPixels.width();
    const auto height = viewportPixels.height();
    if (team != domain::Team::Red && team != domain::Team::Blue) {
        return std::nullopt;
    }
    if (!std::isfinite(width) || !std::isfinite(height) || width <= 0 || height <= 0) {
        return std::nullopt;
    }

    const auto scaleX = width / fieldWidthMetres;
    const auto scaleY = height / fieldHeightMetres;
    if (!std::isnormal(std::min(scaleX, scaleY))) {
        return std::nullopt;
    }

    // 受限方向直接沿用视口边长，防止乘除舍入形成极窄留白，漏掉正好落在边缘的点击。
    const auto mapWidth = scaleX <= scaleY ? width : std::min(width, scaleY * fieldWidthMetres);
    const auto mapHeight = scaleY <= scaleX ? height : std::min(height, scaleX * fieldHeightMetres);
    const QRectF rect((width - mapWidth) / 2, (height - mapHeight) / 2, mapWidth, mapHeight);
    if (rect.right() <= rect.left() || rect.bottom() <= rect.top() || !finitePoint(rect.bottomRight())) {
        return std::nullopt;
    }
    return FieldProjection(rect, team);
}

QPointF FieldProjection::orientNormalized(QPointF point) const
{
    // 屏幕 Y 朝下。红方翻 Y，蓝方翻 X，同一变换再做一次即可还原。
    if (team_ == domain::Team::Blue) {
        return {1 - point.x(), point.y()};
    }
    return {point.x(), 1 - point.y()};
}

std::optional<QPointF> FieldProjection::toScreen(QPointF metres) const
{
    if (!domain::insideFieldMetres(metres.x(), metres.y())) {
        return std::nullopt;
    }
    const auto point = orientNormalized({metres.x() / fieldWidthMetres, metres.y() / fieldHeightMetres});
    return QPointF(rect_.left() + point.x() * rect_.width(), rect_.top() + point.y() * rect_.height());
}

std::optional<QPointF> FieldProjection::toField(QPointF screenPixels) const
{
    if (!finitePoint(screenPixels) || !rect_.contains(screenPixels)) {
        return std::nullopt;
    }
    // 用实际边界之差归一化，即使两侧留白很大，右边和下边仍准确对应 1。
    const auto u = (screenPixels.x() - rect_.left()) / (rect_.right() - rect_.left());
    const auto v = (screenPixels.y() - rect_.top()) / (rect_.bottom() - rect_.top());
    const auto point = orientNormalized({u, v});
    return QPointF(point.x() * fieldWidthMetres, point.y() * fieldHeightMetres);
}

std::optional<double> FieldProjection::rotationDegrees(double yawDegrees) const
{
    if (!std::isfinite(yawDegrees)) {
        return std::nullopt;
    }
    // 先取余再转蓝方视角，避免超大有限值吞掉半圈修正。
    constexpr double fullTurnDegrees = 360.0;
    auto angle = std::fmod(yawDegrees, fullTurnDegrees);
    if (team_ == domain::Team::Blue) {
        angle += fullTurnDegrees / 2;
    }
    if (angle < 0) {
        angle += fullTurnDegrees;
    }
    if (angle >= fullTurnDegrees) {
        angle -= fullTurnDegrees;
    }
    return angle == 0.0 ? 0.0 : angle;
}

} // namespace rm27::presentation
