#include "ClientViewModel.h"
#include "domain/FieldBounds.h"
#include <QRegularExpression>
#include <cmath>
#include <charconv>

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

bool readMetres(const QString &text, double maximum, std::optional<float> &field)
{
    bool ok = false;
    const auto value = text.trimmed().toDouble(&ok);
    if (!ok || !std::isfinite(value) || value < 0 || value > maximum) return false;
    const auto metres = static_cast<float>(value);
    if (value != 0 && metres == 0) return false;
    field = metres;
    return true;
}
} // namespace

QString ClientViewModel::checkMapDraft(const QString &context, int scope, const QString &recipients,
                                       int style, const QString &icon, int type, const QString &x,
                                       const QString &y, const QString &opponent) const
{
    if (!commanderSeat() || context.isEmpty() || context != draftContext_)
        return QStringLiteral("请等待当前指挥席身份。");
    domain::MapClickCmd draft;
    draft.is_send_all = scope;
    draft.mode = style;
    draft.type = type;
    std::vector<std::uint32_t> ids;
    if (scope == 0 && !recipients.trimmed().isEmpty()) {
        if (recipients.size() > 100) return QStringLiteral("接收列表过长，最多填写 7 个编号。");
        const auto entries = recipients.split(QRegularExpression(QStringLiteral("[,，]")));
        for (const auto &entry : entries) {
            const auto id = readId(entry);
            if (!id) return QStringLiteral("接收编号请用逗号分隔，不能留空。");
            ids.push_back(*id);
        }
    }
    if (style == 4 && icon.size() == 1) draft.ascii = icon.front().unicode();
    if (type == 1) {
        if (!readMetres(x, domain::fieldWidthMetres, draft.map_x)
            || !readMetres(y, domain::fieldHeightMetres, draft.map_y))
            return QStringLiteral("请填写场地米值，X 在 0–28 之间，Y 在 0–15 之间。");
    } else if (type == 2) {
        draft.enemy_id = readId(opponent);
    }

    const auto checked = session_.checkMapDraft(context.toULongLong(), draft, ids);
    if (const auto *error = std::get_if<QString>(&checked)) return *error;
    const auto &mark = std::get<domain::MapClickCmd>(checked);
    const auto scopeText = mark.robot_id
        ? QStringLiteral("指定编号 %1").arg(QString::fromLatin1(QByteArray::fromStdString(*mark.robot_id).toHex(' ').toUpper()))
        : scope == 1 ? QStringLiteral("广播，不含哨兵") : QStringLiteral("广播，含哨兵");
    const auto target = type == 1
        ? QStringLiteral("地图 (%1, %2) m").arg(formatMetres(*mark.map_x), formatMetres(*mark.map_y))
        : QStringLiteral("对方 ID %1").arg(*mark.enemy_id);
    return QStringLiteral("格式通过 · %1 · %2 · 未发送").arg(scopeText, target);
}

} // namespace rm27::presentation
