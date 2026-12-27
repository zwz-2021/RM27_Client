#include "ClientViewModel.h"

namespace rm27::presentation {
namespace {

QString funding(const domain::HeavyResources &resources, std::uint32_t cost)
{
    const auto difference = resources.shortfall(cost);
    if (!difference) return QStringLiteral("当前金币未知");
    if (*difference) return QStringLiteral("还差 %1 金币").arg(*difference);
    return QStringLiteral("余额可覆盖本次费用");
}

} // namespace

void ClientViewModel::refreshHeavyResources()
{
    const auto resources = heavySeat() ? session_.heavyResources() : std::nullopt;
    const auto balance = resources && resources->balance ? QString::number(*resources->balance) : QStringLiteral("未知");
    if (balance != heavyBalance_) {
        heavyBalance_ = balance;
        emit heavyBalanceChanged();
    }
}

QString ClientViewModel::checkAmmoExchange(int calibre, const QString &input) const
{
    const auto resources = session_.heavyResources();
    if (!heavySeat() || !resources) return QStringLiteral("请等待有效重装身份。");
    const auto rule = domain::ordinaryAmmo(calibre);
    if (!rule) return QStringLiteral("未知口径。");

    const auto text = input.trimmed();
    for (auto c : text)
        if (c < QLatin1Char('0') || c > QLatin1Char('9')) return QStringLiteral("发数请填正整数。");
    bool ok = false;
    const auto rounds = text.toUInt(&ok);
    if (!ok || !rounds) return QStringLiteral("请填写有效的正整数发数。");
    if (rounds > rule->teamCap)
        return QStringLiteral("已超过 %1 mm 全队兑换上限 %2 发。").arg(calibre).arg(rule->teamCap);
    const auto price = rule->price(rounds);
    if (!price) return QStringLiteral("%1 mm 普通兑换须为 %2 发的整数倍。").arg(calibre).arg(rule->unit);
    return QStringLiteral("%1 mm 普通兑换 %2 发需 %3 金币，%4。全队上限 %5 发，剩余额度未知。")
        .arg(calibre).arg(rounds).arg(*price).arg(funding(*resources, *price)).arg(rule->teamCap);
}

} // namespace rm27::presentation
