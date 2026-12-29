#include "ClientViewModel.h"

#include "DisplayText.h"
#include "FieldProjection.h"
#include "FieldReadings.h"

#include <utility>

namespace rm27::presentation {
namespace {

std::optional<FieldProjection> fieldProjection(ClientViewModel::FieldView view, double width, double height)
{
    if (view != ClientViewModel::FieldRed && view != ClientViewModel::FieldBlue) {
        return std::nullopt;
    }
    const auto team = view == ClientViewModel::FieldBlue ? domain::Team::Blue : domain::Team::Red;
    return FieldProjection::fit({width, height}, team);
}

QVariantMap projectPosition(const domain::PositionReading &reading, ClientViewModel::FieldView view,
                            double width, double height)
{
    const auto *sample = fresh(reading.sample);
    if (!sample || !sample->x || !sample->y) {
        return {};
    }
    const auto layout = fieldProjection(view, width, height);
    if (!layout) {
        return {};
    }
    const auto centre = layout->toScreen({*sample->x, *sample->y});
    if (!centre) {
        return {};
    }

    QVariantMap result{{QStringLiteral("centre"), *centre}};
    if (sample->yaw) {
        if (const auto angle = layout->rotationDegrees(*sample->yaw)) {
            result.insert(QStringLiteral("rotation"), *angle);
        }
    }
    return result;
}

// 提交所有读数后再发通知，避免观察者在换席时看到两种身份的数据。
template<typename T>
bool replaceIfChanged(T &current, T next)
{
    if (current == next) {
        return false;
    }
    current = std::move(next);
    return true;
}

} // namespace

ClientViewModel::FieldView ClientViewModel::resolvedFieldView() const
{
    if ((!infantrySeat() && !commanderSeat()) || !session_.active()
        || session_.connectionState() != domain::ConnectionState::Connected) {
        return FieldWaiting;
    }
    if (session_.identityRejected()) {
        return FieldUnmatched;
    }

    const auto &sample = session_.basicState().robotStatic;
    if (!sample.value) {
        return FieldWaiting;
    }
    if (sample.stale) {
        return FieldExpired;
    }

    // 配置决定显示哪一页。只有编号相符的实收身份才能决定红蓝视角。
    const auto robot = sample.value->identity();
    if (!robot || robot->id != static_cast<std::uint32_t>(session_.robotId())) {
        return FieldUnmatched;
    }
    return robot->team == domain::Team::Blue ? FieldBlue : FieldRed;
}

void ClientViewModel::refreshFieldView()
{
    const auto next = resolvedFieldView();
    QVariantMap position;
    QVariantMap path;
    QVariantMap mapClick;
    QVariantList radar;
    QList<QPointF> points;
    if (next == FieldRed || next == FieldBlue) {
        const auto &state = session_.basicState();
        if (session_.receivesRadar()) {
            radar = fieldRadarReadout(state.radar);
        }
        if (session_.receivesMapClick()) {
            mapClick = fieldMapClickReadout(state.mapClick);
        }
        if (session_.receivesOwnPosition()) {
            position = fieldPositionReadout(state.robotPosition);
        }
        if (session_.receivesPathPlan()) {
            path = fieldPathReadout(state.robotPath);
            points = pathCoordinates(state.robotPath);
        }
    }
    const bool viewChanged = replaceIfChanged(fieldView_, next);
    const bool positionChanged = replaceIfChanged(fieldPosition_, std::move(position));
    const bool radarChanged = replaceIfChanged(fieldRadar_, std::move(radar));
    const bool mapClickChanged = replaceIfChanged(fieldMapClick_, std::move(mapClick));
    const bool pathChanged = replaceIfChanged(fieldPath_, std::move(path));
    // 起点和点数相同，路径形状也可能变化。路径点独立通知。
    const bool pointsChanged = replaceIfChanged(fieldPathPoints_, std::move(points));

    if (viewChanged) {
        emit fieldViewChanged();
    }
    if (positionChanged) {
        emit fieldPositionChanged();
    }
    if (radarChanged) {
        emit fieldRadarChanged();
    }
    if (mapClickChanged) {
        emit fieldMapClickChanged();
    }
    if (pathChanged) {
        emit fieldPathChanged();
    }
    if (pointsChanged) {
        emit fieldPathPointsChanged();
    }
}

QVariantMap ClientViewModel::fieldMarker(double width, double height) const
{
    if (fieldPosition_.isEmpty()) {
        return {};
    }
    return projectPosition(session_.basicState().robotPosition, fieldView_, width, height);
}

QVariantMap ClientViewModel::fieldSentryMarker(double width, double height) const
{
    // P-007 指挥的接入编号和己方哨兵不同，不能用接入号去全局血量表找位置。
    if (!session_.receivesSentryPosition() || !session_.draftGeneration()) {
        return {};
    }
    return projectPosition(session_.basicState().sentryPosition, fieldView_, width, height);
}

QRectF ClientViewModel::fieldRect(double width, double height) const
{
    const auto layout = fieldProjection(fieldView_, width, height);
    return layout ? layout->rect() : QRectF{};
}

QVariant ClientViewModel::fieldMetresAt(double width, double height, QPointF pixel) const
{
    const auto layout = fieldProjection(fieldView_, width, height);
    const auto point = layout ? layout->toField(pixel) : std::nullopt;
    return point ? QVariant(*point) : QVariant{};
}

QVariant ClientViewModel::fieldScreenPoint(double width, double height, QPointF metres) const
{
    const auto layout = fieldProjection(fieldView_, width, height);
    const auto point = layout ? layout->toScreen(metres) : std::nullopt;
    return point ? QVariant(*point) : QVariant{};
}

} // namespace rm27::presentation
