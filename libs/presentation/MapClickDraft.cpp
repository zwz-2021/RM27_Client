#include "ClientViewModel.h"

#include "FieldReadings.h"
#include "domain/FieldBounds.h"
#include "domain/PositionAccess.h"

#include <QRegularExpression>

#include <charconv>
#include <cmath>
#include <utility>

namespace rm27::presentation {
namespace {

std::optional<std::uint32_t> readId(const QString &text)
{
    bool ok = false;
    const auto id = text.trimmed().toUInt(&ok, 10);
    return ok ? std::optional<std::uint32_t>{id} : std::nullopt;
}

QString formatMetres(float value)
{
    char data[32];
    const auto result = std::to_chars(data, data + sizeof data, value, std::chars_format::general);
    return QString::fromLatin1(data, result.ptr - data);
}

std::optional<float> readMetres(const QString &text, double maximumMetres)
{
    bool ok = false;
    const auto value = text.trimmed().toDouble(&ok);
    if (!ok || !std::isfinite(value) || value < 0 || value > maximumMetres) {
        return std::nullopt;
    }
    // 先按输入精度检查边界，再转成线上 float。非零输入不能因下溢被填成原点。
    const auto metres = static_cast<float>(value);
    if (value != 0 && metres == 0) {
        return std::nullopt;
    }
    return metres;
}

QVariantMap imagePoint(float xMetres, float yMetres)
{
    return {{QStringLiteral("u"), xMetres / domain::fieldWidthMetres},
            {QStringLiteral("v"), 1 - yMetres / domain::fieldHeightMetres}};
}

QString readRecipients(const QString &text, std::vector<std::uint32_t> &ids)
{
    constexpr int maximumInputCharacters = 100;
    if (text.trimmed().isEmpty()) {
        return {};
    }
    if (text.size() > maximumInputCharacters) {
        return QStringLiteral("接收列表过长，最多填写 %1 个编号。").arg(domain::mapClickRecipientBytes);
    }
    static const QRegularExpression separator(QStringLiteral("[,，]"));
    const auto entries = text.split(separator);
    for (const auto &entry : entries) {
        const auto id = readId(entry);
        if (!id) {
            return QStringLiteral("接收编号请用逗号分隔，不能留空。");
        }
        ids.push_back(*id);
    }
    return {};
}

QString readTarget(domain::MapClickCmd &draft, const QString &x, const QString &y, const QString &opponent)
{
    const auto mode = domain::mapClickMode(draft.type);
    if (mode == domain::MarkerMode::Opponent) {
        draft.enemy_id = readId(opponent);
    } else if (mode == domain::MarkerMode::Map) {
        draft.map_x = readMetres(x, domain::fieldWidthMetres);
        draft.map_y = readMetres(y, domain::fieldHeightMetres);
        if (!draft.map_x || !draft.map_y) {
            return QStringLiteral("请填写场地米值，X 在 0–%1 之间，Y 在 0–%2 之间。")
                .arg(domain::fieldWidthMetres).arg(domain::fieldHeightMetres);
        }
    }
    return {};
}

QString checkedScopeText(const domain::MapClickCmd &mark)
{
    if (mark.robot_id) {
        return QStringLiteral("指定编号 %1").arg(mapRecipientHex(*mark.robot_id));
    }
    return domain::mapClickScope(mark.is_send_all) == domain::MarkerScope::WithoutSentry
        ? QStringLiteral("广播，不含哨兵") : QStringLiteral("广播，含哨兵");
}

QString checkedDraftText(const domain::MapClickCmd &mark)
{
    const auto target = domain::mapClickMode(mark.type) == domain::MarkerMode::Map
        ? QStringLiteral("地图 (%1, %2) m").arg(formatMetres(*mark.map_x), formatMetres(*mark.map_y))
        : QStringLiteral("对方 ID %1").arg(*mark.enemy_id);
    return QStringLiteral("格式通过 · %1 · %2 · 未发送").arg(checkedScopeText(mark), target);
}

struct MapInput {
    domain::MapClickCmd draft;
    std::vector<std::uint32_t> ids;
};

std::variant<MapInput, QString> readMapInput(int scope, const QString &recipients, int style,
                                             const QString &icon, int type, const QString &x,
                                             const QString &y, const QString &opponent)
{
    domain::MapClickCmd draft;
    draft.is_send_all = scope;
    draft.mode = style;
    draft.type = type;
    std::vector<std::uint32_t> ids;
    if (domain::mapClickScope(draft.is_send_all) == domain::MarkerScope::Designated) {
        const auto error = readRecipients(recipients, ids);
        if (!error.isEmpty()) {
            return error;
        }
    }
    if (domain::mapClickKind(draft.mode) == domain::MarkerKind::Custom && icon.size() == 1) {
        draft.ascii = icon.front().unicode();
    }
    const auto targetError = readTarget(draft, x, y, opponent);
    if (!targetError.isEmpty()) {
        return targetError;
    }

    return MapInput{std::move(draft), std::move(ids)};
}

} // namespace

QVariantMap ClientViewModel::draftField() const
{
    if (!commanderSeat() || !session_.draftGeneration()) {
        return {};
    }
    const auto robot = session_.basicState().robotStatic.value->identity();
    const auto groundIds = [](domain::Team team) {
        QVariantList ids;
        for (const int id : domain::fieldRobotIds(team)) {
            ids.append(id);
        }
        return ids;
    };
    QVariantList icons;
    for (std::uint32_t code = 'A'; code <= 'Z'; ++code) {
        if (const auto letter = domain::mapClickIcon(code)) {
            const QString glyph{QLatin1Char(*letter)};
            icons.append(QVariantMap{{QStringLiteral("glyph"), glyph},
                                     {QStringLiteral("label"), QStringLiteral("%1  ·  ASCII %2").arg(glyph).arg(code)}});
        }
    }
    const auto opponent = robot->team == domain::Team::Red ? domain::Team::Blue : domain::Team::Red;
    return {{QStringLiteral("recipients"), groundIds(robot->team)},
            {QStringLiteral("opponents"), groundIds(opponent)},
            {QStringLiteral("icons"), icons},
            {QStringLiteral("width"), domain::fieldWidthMetres},
            {QStringLiteral("height"), domain::fieldHeightMetres},
            {QStringLiteral("sentryId"), domain::sentryRobotId(robot->team)},
            {QStringLiteral("blue"), robot->team == domain::Team::Blue}};
}

QVariantMap ClientViewModel::pickMapTarget(const QString &context, double u, double v) const
{
    if (!commanderSeat() || context.isEmpty() || context.toULongLong() != session_.draftGeneration()) {
        return {};
    }
    if (!(u >= 0 && u <= 1 && v >= 0 && v <= 1)) {
        return {};
    }
    // P-004 点击和标记共用图片的局部坐标，Qt 已经撤销蓝方半圈旋转。
    return {{QStringLiteral("x"), formatMetres(static_cast<float>(u * domain::fieldWidthMetres))},
            {QStringLiteral("y"), formatMetres(static_cast<float>((1 - v) * domain::fieldHeightMetres))}};
}

QVariantMap ClientViewModel::mapTargetMarker(const QString &x, const QString &y) const
{
    if (!commanderSeat() || !session_.draftGeneration()) {
        return {};
    }
    const auto xMetres = readMetres(x, domain::fieldWidthMetres);
    const auto yMetres = readMetres(y, domain::fieldHeightMetres);
    if (!xMetres || !yMetres) {
        return {};
    }
    auto marker = imagePoint(*xMetres, *yMetres);
    marker.insert(QStringLiteral("point"), QPointF(*xMetres, *yMetres));
    return marker;
}

QVariantMap ClientViewModel::sentryMapMarker() const
{
    if (!commanderSeat() || !session_.draftGeneration()) {
        return {};
    }
    const auto &reading = session_.basicState().sentryPosition.sample;
    if (!reading.value || reading.stale) {
        return {};
    }
    const auto &pose = *reading.value;
    if (!pose.x || !pose.y || !domain::insideFieldMetres(*pose.x, *pose.y)) {
        return {};
    }
    auto marker = imagePoint(*pose.x, *pose.y);
    if (pose.yaw) {
        // 只折算图标角度，读数保留原值。
        marker.insert(QStringLiteral("yaw"), std::fmod(*pose.yaw, 360.0f));
    }
    return marker;
}

QString ClientViewModel::checkMapDraft(const QString &context, int scope, const QString &recipients,
                                       int style, const QString &icon, int type, const QString &x,
                                       const QString &y, const QString &opponent) const
{
    return reviewMapDraft(context, scope, recipients, style, icon, type, x, y, opponent)
        .value(QStringLiteral("text")).toString();
}

QVariantMap ClientViewModel::reviewMapDraft(const QString &context, int scope, const QString &recipients,
                                           int style, const QString &icon, int type, const QString &x,
                                           const QString &y, const QString &opponent) const
{
    const auto invalid = [](const QString &error) {
        return QVariantMap{{QStringLiteral("text"), error}, {QStringLiteral("error"), error}};
    };
    if (!commanderSeat() || context.isEmpty() || context != draftContext_) {
        return invalid(QStringLiteral("请等待当前指挥席身份。"));
    }
    auto input = readMapInput(scope, recipients, style, icon, type, x, y, opponent);
    if (const auto *error = std::get_if<QString>(&input)) {
        return invalid(*error);
    }
    auto &[draft, ids] = std::get<MapInput>(input);
    auto checked = session_.checkMapDraft(context.toULongLong(), std::move(draft), ids);
    if (const auto *error = std::get_if<QString>(&checked)) {
        return invalid(*error);
    }
    auto &mark = std::get<domain::MapClickCmd>(checked);
    // 原接口保留格式核对结果。诊断编号即便符合格式，也不能据此启用发送。
    const auto text = checkedDraftText(mark);
    const auto error = application::ClientSession::prepareMapClick(mark);
    QVariantMap review{{QStringLiteral("text"), text}, {QStringLiteral("error"), error}};
    if (error.isEmpty()) {
        review.insert(QStringLiteral("parameters"), mapClickParameters(mark));
    }
    return review;
}

QString ClientViewModel::sendMapClick(const QString &context, int scope, const QString &recipients,
                                      int style, const QString &icon, int type, const QString &x,
                                      const QString &y, const QString &opponent)
{
    auto input = readMapInput(scope, recipients, style, icon, type, x, y, opponent);
    if (const auto *error = std::get_if<QString>(&input)) {
        return *error;
    }
    auto &[draft, ids] = std::get<MapInput>(input);
    return session_.sendMapClick(context.toULongLong(), std::move(draft), ids);
}

} // namespace rm27::presentation
