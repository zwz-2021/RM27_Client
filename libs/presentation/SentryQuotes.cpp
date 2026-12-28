#include "ClientViewModel.h"

#include "DisplayText.h"
#include "domain/PositionAccess.h"
#include "domain/SentryIntervention.h"

#include <utility>

namespace rm27::presentation {

namespace {

using Policy = domain::SentryIntervention;

QString balanceComparison(std::optional<std::uint32_t> shortfallCoins, const QString &enough)
{
    if (!shortfallCoins) {
        return QStringLiteral("余额未知");
    }
    return *shortfallCoins ? QStringLiteral("还差 %1").arg(*shortfallCoins) : enough;
}

QString sentryCostText(const Policy &policy, const Policy::Totals &cost)
{
    const auto comparison = [&policy](std::uint32_t costCoins) {
        return balanceComparison(policy.shortfall(costCoins), QStringLiteral("余额足够"));
    };
    return QStringLiteral("基本费用 %1 金币。自动合计 %2（%3），半自动合计 %4（%5）。")
        .arg(cost.base).arg(cost.automatic).arg(comparison(cost.automatic))
        .arg(cost.semiAutomatic).arg(comparison(cost.semiAutomatic));
}

QString sentryHealQuote(const Policy &policy)
{
    const auto totals = policy.healTotals();
    if (!totals) {
        return QStringLiteral("缺少有效比赛剩余时间，远程回血基本费用与合计未知。");
    }
    return QStringLiteral("远程回血") + sentryCostText(policy, *totals);
}

} // namespace

QString ClientViewModel::sentryStockText() const
{
    const auto policy = session_.sentryIntervention();
    const auto owner = domain::identifyRobot(session_.robotId());
    if (!policy || !owner) {
        return {};
    }

    auto text = QStringLiteral("己方哨兵 %1 · ").arg(domain::sentryRobotId(owner->team));
    if (policy->stock) {
        text += QStringLiteral("血量 %1 · 剩余累计发弹量 %2")
                    .arg(number(policy->stock->health), number(policy->stock->cumulativeAmmo));
    } else {
        text += policy->stockStale ? QStringLiteral("全局单位数据已过期") : QStringLiteral("等待全局单位数据");
    }
    if (policy->supplyIfUnclaimed) {
        text += QStringLiteral("。己方补给区若从未领取，已累积 %1 发。实际未领量未知，与付费补弹分开。")
                    .arg(*policy->supplyIfUnclaimed);
    }
    return text;
}

QVariantMap ClientViewModel::sentryAmmoTotals() const
{
    const auto policy = session_.sentryIntervention();
    if (!policy) {
        return {};
    }
    // §2.2.31 指令不含实际发数，报价仅供核对最小一档。
    QVariantMap result;
    for (const auto command : {domain::sentryCommand::ordinaryAmmo, domain::sentryCommand::remoteAmmo}) {
        const auto quote = Policy::minimumAmmo(command);
        if (!quote) {
            continue;
        }
        auto text = QStringLiteral("仅按 17 mm 最小一档 %1 发估算，").arg(quote->rounds)
            + sentryCostText(*policy, quote->cost);
        if (command == domain::sentryCommand::remoteAmmo) {
            text += QStringLiteral("须脱战，成功后 %1 秒生效。").arg(domain::RemoteAmmo::delaySeconds);
        } else {
            text += QStringLiteral("须激活可兑换的增益点。");
        }
        result.insert(QString::number(command), text + QStringLiteral("实际发数、控制方式和资格请核对官方端。"));
    }
    return result;
}

void ClientViewModel::refreshSentryQuotes()
{
    QString surcharge;
    QString healTotal;
    if (const auto policy = session_.sentryIntervention()) {
        healTotal = sentryHealQuote(*policy);
        const auto comparison = balanceComparison(policy->automaticShortfall(), QStringLiteral("附加费已够"));
        surcharge = QStringLiteral("当前金币 %1  ·  自动另付 %2（%3）  ·  半自动附加费 %4")
                        .arg(policy->balance ? QString::number(*policy->balance) : QStringLiteral("未知"))
                        .arg(policy->automaticFee).arg(comparison).arg(policy->semiAutomaticFee);
    }
    if (surcharge != sentrySurcharge_ || healTotal != sentryHealTotal_) {
        sentryHealTotal_ = std::move(healTotal);
        sentrySurcharge_ = std::move(surcharge);
        emit sentrySurchargeChanged();
    }
}

} // namespace rm27::presentation
