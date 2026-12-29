#include "FieldReadings.h"

#include "DisplayText.h"

#include <utility>

namespace rm27::presentation {
namespace {

QString radarLocation(const domain::RadarTarget &target)
{
    switch (target.pointState()) {
    case domain::RadarPointState::AmbiguousZero: return QStringLiteral("缺位或原点");
    case domain::RadarPointState::OutsideField: return QStringLiteral("场外");
    case domain::RadarPointState::InField:
        return target.raw.target_pos_x == 0 && target.raw.target_pos_y == 0
            ? QStringLiteral("原点") : QStringLiteral("场内");
    }
    return {};
}

QString radarHighlight(const domain::RadarTarget &target)
{
    const auto prefix = QString::number(target.raw.is_high_light) + QStringLiteral(" · ");
    switch (target.highlight()) {
    case domain::RadarHighlight::None: return prefix + QStringLiteral("无");
    case domain::RadarHighlight::Highlighted: return prefix + QStringLiteral("有");
    case domain::RadarHighlight::PositionOffline: return prefix + QStringLiteral("有，定位离线");
    case domain::RadarHighlight::Unknown: return prefix + QStringLiteral("未知");
    }
    return {};
}

QString radarMapLabel(const domain::RadarTarget &target)
{
    auto label = (target.robot.team == domain::Team::Blue ? QStringLiteral("蓝 ") : QStringLiteral("红 "))
                 + QString::number(target.robot.id);
    switch (target.highlight()) {
    case domain::RadarHighlight::None: break;
    case domain::RadarHighlight::Highlighted: label += QStringLiteral(" · 特殊"); break;
    case domain::RadarHighlight::PositionOffline: label += QStringLiteral(" · 定位离线"); break;
    case domain::RadarHighlight::Unknown: label += QStringLiteral(" · 标识未知"); break;
    }
    return label;
}

QString markerScope(std::optional<std::uint32_t> scope)
{
    using Scope = domain::MarkerScope;
    switch (domain::mapClickScope(scope)) {
    case Scope::Designated: return QStringLiteral("指定客户端");
    case Scope::WithoutSentry: return QStringLiteral("广播（不含哨兵）");
    case Scope::WithSentry: return QStringLiteral("广播（含哨兵）");
    case Scope::Unknown: return QStringLiteral("未知（%1）").arg(*scope);
    case Scope::Missing: return missing;
    }
    return missing;
}

QString markerRecipients(const domain::MapClickReading &reading)
{
    using Layout = domain::RecipientLayout;
    QString layout;
    switch (reading.recipientLayout()) {
    case Layout::Missing: return missing;
    case Layout::InvalidSize: return QStringLiteral("长度异常");
    case Layout::AllZero: layout = QStringLiteral("全零"); break;
    case Layout::Padded: layout = QStringLiteral("尾部补零"); break;
    case Layout::Full: layout = QStringLiteral("七项"); break;
    case Layout::InvalidPadding: layout = QStringLiteral("补零异常"); break;
    }
    QStringList ids;
    for (const unsigned char id : *reading.raw.robot_id) {
        ids.append(QString::number(id));
    }
    return QStringLiteral("%1（%2）").arg(ids.join(QStringLiteral(", ")), layout);
}

QString markerKind(std::optional<std::uint32_t> mode)
{
    using Kind = domain::MarkerKind;
    switch (domain::mapClickKind(mode)) {
    case Kind::Attack: return QStringLiteral("攻击");
    case Kind::Defense: return QStringLiteral("防御");
    case Kind::Alert: return QStringLiteral("警戒");
    case Kind::Custom: return QStringLiteral("自定义");
    case Kind::Unknown: return QStringLiteral("未知（%1）").arg(*mode);
    case Kind::Missing: return missing;
    }
    return missing;
}

QString markerIcon(const domain::MapClickReading &reading)
{
    const auto code = reading.raw.ascii;
    if (reading.kind() != domain::MarkerKind::Custom) {
        return code ? QStringLiteral("图标 未采用（%1）").arg(*code) : QString{};
    }
    if (!code) {
        return QStringLiteral("图标 —");
    }
    if (const auto icon = reading.customIcon()) {
        return QStringLiteral("图标 %1（%2）").arg(QLatin1Char(*icon)).arg(*code);
    }
    return QStringLiteral("图标 无效（%1）").arg(*code);
}

QString markerTarget(const domain::MapClickReading &reading, const domain::MarkerPointIssue *issue)
{
    using Mode = domain::MarkerMode;
    using Issue = domain::MarkerPointIssue;
    switch (reading.markerMode()) {
    case Mode::Missing: return QStringLiteral("模式 —");
    case Mode::Unknown: return QStringLiteral("模式 未知（%1）").arg(*reading.raw.type);
    case Mode::Opponent: return QStringLiteral("对方 ID %1").arg(number(reading.opponentId()));
    case Mode::Map: break;
    }

    const auto metres = [](std::optional<float> value) {
        return value ? float32Text(value) + QStringLiteral(" 米") : missing;
    };
    auto target = QStringLiteral("地图 X %1 · Y %2").arg(metres(reading.raw.map_x), metres(reading.raw.map_y));
    if (issue) {
        switch (*issue) {
        case Issue::MissingCoordinate: target += QStringLiteral("（缺坐标）"); break;
        case Issue::OutsideField: target += QStringLiteral("（场外）"); break;
        case Issue::NonFinite:
        case Issue::NotMap: break; // 进入坐标展示前已排除。
        }
    }
    return target;
}

QString pathMetres(std::optional<std::uint32_t> startDm)
{
    if (!startDm) {
        return missing;
    }
    // P-004 起点单位为分米。直接拆分整数，场外值也不截断。
    constexpr unsigned decimetresPerMetre = 10;
    const auto metres = QString::number(*startDm / decimetresPerMetre);
    const auto remainder = *startDm % decimetresPerMetre;
    return remainder ? metres + QLatin1Char('.') + QString::number(remainder) : metres;
}

QString pathIntention(const std::optional<std::uint32_t> &value)
{
    if (!value) {
        return missing;
    }
    switch (*value) {
    case 1: return QStringLiteral("攻击（1）");
    case 2: return QStringLiteral("防守（2）");
    case 3: return QStringLiteral("移动（3）");
    default: return QStringLiteral("未知（%1）").arg(*value);
    }
}

QString pathProblemText(const domain::PathProblem &problem, const domain::RobotPathPlanInfo &raw)
{
    using Issue = domain::PathIssue;
    switch (problem.issue) {
    case Issue::MissingStart:
        if (!raw.start_pos_x && !raw.start_pos_y) {
            return QStringLiteral("缺少起点 X、Y");
        }
        return !raw.start_pos_x ? QStringLiteral("缺少起点 X") : QStringLiteral("缺少起点 Y");
    case Issue::StartOutside: return QStringLiteral("起点在场外");
    case Issue::PointOutside: return QStringLiteral("第 %1 个点在场外").arg(problem.index + 1);
    case Issue::OffsetCount:
    case Issue::OffsetX:
    case Issue::OffsetY:
        break; // 会话在保存前已拒绝非法增量。
    }
    return QStringLiteral("路径增量无效");
}

} // namespace

QVariantList fieldRadarReadout(const domain::BasicSample<domain::RadarReading> &sample)
{
    const auto *reading = fresh(sample);
    if (!reading) {
        return {};
    }

    QVariantList rows;
    rows.reserve(reading->targets.size());
    for (const auto &target : reading->targets) {
        const auto &robot = target.robot;
        const auto point = target.metres();
        QVariantMap row{
            {QStringLiteral("id"), static_cast<int>(robot.id)},
            {QStringLiteral("enemy"), robot.team != reading->receiver},
            {QStringLiteral("blue"), robot.team == domain::Team::Blue},
            {QStringLiteral("role"), roleName(robot.role)},
            {QStringLiteral("x"), QString::number(point.xMetres, 'f', 2)},
            {QStringLiteral("y"), QString::number(point.yMetres, 'f', 2)},
            {QStringLiteral("location"), radarLocation(target)},
            {QStringLiteral("highlight"), radarHighlight(target)}
        };
        // 只画场内实收点。定位离线仍显示上报值，缺位和场外点不裁剪到边线。
        if (target.pointState() == domain::RadarPointState::InField) {
            row.insert(QStringLiteral("point"), QPointF(point.xMetres, point.yMetres));
            row.insert(QStringLiteral("mapLabel"), radarMapLabel(target));
        }
        rows.append(std::move(row));
    }
    return rows;
}

QString mapRecipientHex(const std::string &bytes)
{
    return QString::fromLatin1(QByteArray::fromStdString(bytes).toHex(' ').toUpper());
}

QVariantMap mapClickParameters(const domain::MapClickCmd &mark)
{
    QString scope = markerScope(mark.is_send_all);
    QString bytes;
    if (mark.robot_id) {
        QStringList ids;
        for (const unsigned char id : *mark.robot_id) {
            if (id == 0) {
                break;
            }
            ids.append(QString::number(id));
        }
        scope = QStringLiteral("接收  %1").arg(ids.join(QStringLiteral("、")));
        bytes = mapRecipientHex(*mark.robot_id);
    }
    auto kind = markerKind(mark.mode);
    if (mark.ascii) {
        kind += QStringLiteral(" %1（%2）").arg(QLatin1Char(static_cast<char>(*mark.ascii))).arg(*mark.ascii);
    }
    const auto target = mark.enemy_id
        ? QStringLiteral("对方 ID %1").arg(*mark.enemy_id)
        : QStringLiteral("(%1, %2) m").arg(float32Text(mark.map_x), float32Text(mark.map_y));
    return {{QStringLiteral("summary"), QStringLiteral("%1 · %2\n%3").arg(kind, target, scope)},
            {QStringLiteral("recipientHex"), bytes}};
}

QVariantMap fieldMapClickReadout(const domain::BasicSample<domain::MapClickReading> &sample)
{
    if (!sample.value) {
        return {{QStringLiteral("state"), status(sample)}};
    }
    const auto &reading = *sample.value;
    const auto &raw = reading.raw;
    const bool hasFields = raw.is_send_all || raw.robot_id || raw.mode || raw.enemy_id || raw.ascii
        || raw.type || raw.map_x || raw.map_y;
    if (!hasFields) {
        return {{QStringLiteral("state"), QStringLiteral("空样本")}};
    }

    const auto point = reading.mapPoint();
    const auto *issue = std::get_if<domain::MarkerPointIssue>(&point);
    const auto glyph = reading.customIcon();
    QVariantMap row{
        {QStringLiteral("state"), status(sample)},
        {QStringLiteral("scopeText"), markerScope(reading.raw.is_send_all)},
        {QStringLiteral("kindText"), markerKind(reading.raw.mode)},
        {QStringLiteral("scope"), QStringLiteral("范围 %1").arg(markerScope(reading.raw.is_send_all))},
        {QStringLiteral("recipients"), QStringLiteral("编号 %1").arg(markerRecipients(reading))},
        {QStringLiteral("kind"), QStringLiteral("类型 %1").arg(markerKind(reading.raw.mode))},
        {QStringLiteral("icon"), markerIcon(reading)},
        {QStringLiteral("target"), markerTarget(reading, issue)},
        {QStringLiteral("badPadding"), reading.recipientLayout() == domain::RecipientLayout::InvalidPadding},
        {QStringLiteral("badIcon"), reading.kind() == domain::MarkerKind::Custom && raw.ascii && !glyph},
        {QStringLiteral("badPoint"), reading.markerMode() == domain::MarkerMode::Map && issue}
    };
    // 对手编号不能当作坐标。点位直接用米值，避免从显示文本反算。
    if (const auto *metres = std::get_if<domain::FieldPoint>(&point)) {
        row.insert(QStringLiteral("point"), QPointF(metres->xMetres, metres->yMetres));
        if (glyph) {
            row.insert(QStringLiteral("glyph"), QString(QLatin1Char(*glyph)));
        }
    }
    return row;
}

QVariantMap fieldPathReadout(const domain::BasicSample<domain::PathReading> &sample)
{
    const auto *raw = sample.value ? &sample.value->raw : nullptr;
    const auto *problem = raw ? std::get_if<domain::PathProblem>(&sample.value->geometry) : nullptr;
    QString detail;
    if (problem) {
        detail = pathProblemText(*problem, *raw);
    } else if (raw) {
        detail = QStringLiteral("%1 个路径点").arg(domain::RobotPathPlanInfo::offsetCount);
    }
    return {{QStringLiteral("state"), problem ? QStringLiteral("无法落图") : status(sample)},
            {QStringLiteral("detail"), detail},
            {QStringLiteral("sender"), raw ? number(raw->sender_id) : QString{}},
            {QStringLiteral("intention"), raw ? pathIntention(raw->intention) : QString{}},
            {QStringLiteral("x"), raw ? pathMetres(raw->start_pos_x) : QString{}},
            {QStringLiteral("y"), raw ? pathMetres(raw->start_pos_y) : QString{}}};
}

QList<QPointF> pathCoordinates(const domain::BasicSample<domain::PathReading> &sample)
{
    const auto *reading = fresh(sample);
    const auto *path = reading ? std::get_if<domain::PathGeometry>(&reading->geometry) : nullptr;
    if (!path) {
        return {};
    }

    QList<QPointF> points;
    points.reserve(1 + domain::RobotPathPlanInfo::offsetCount);
    points.emplaceBack(path->start.xMetres, path->start.yMetres);
    for (const auto &point : path->points) {
        points.emplaceBack(point.xMetres, point.yMetres);
    }
    return points;
}

} // namespace rm27::presentation
