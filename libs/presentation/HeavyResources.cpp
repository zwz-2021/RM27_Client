#include "ClientViewModel.h"

#include "DecimalInput.h"
#include "domain/BaseLogistics.h"

namespace rm27::presentation {
namespace {

QString blockReason(domain::ResourceBlock reason)
{
    using Block = domain::ResourceBlock;
    switch (reason) {
    case Block::None: return {};
    case Block::UnknownMatch: return QStringLiteral("比赛状态缺失、过期或不完整");
    case Block::OutsideMatch: return QStringLiteral("当前不在比赛阶段");
    case Block::Paused: return QStringLiteral("比赛已暂停");
    case Block::UnknownRobot: return QStringLiteral("机器人连接或上场状态未知");
    case Block::Disconnected: return QStringLiteral("机器人未连接");
    case Block::OffField: return QStringLiteral("机器人未上场");
    case Block::UnknownLife: return QStringLiteral("存活状态未知");
    case Block::Alive: return QStringLiteral("已存活，无需复活");
    case Block::Dead: return QStringLiteral("已战亡，无法补给");
    case Block::NoDynamic: return QStringLiteral("等待本次存活期间的动态状态");
    case Block::StaleDynamic: return QStringLiteral("动态状态已过期");
    case Block::UnknownCombat: return QStringLiteral("未提供脱战状态");
    case Block::InCombat: return QStringLiteral("尚未脱战");
    case Block::NoRespawn: return QStringLiteral("未收到本机复活状态");
    case Block::StaleRespawn: return QStringLiteral("复活状态已过期");
    case Block::UnknownPending: return QStringLiteral("未提供待复活状态");
    case Block::NotPending: return QStringLiteral("当前不处于待复活状态");
    case Block::UnknownProgress: return QStringLiteral("复活读条数据不完整或总值无效");
    case Block::Incomplete: return QStringLiteral("复活读条未完成");
    case Block::UnknownPermission: return QStringLiteral("未提供本项许可");
    case Block::Denied: return QStringLiteral("裁判系统未许可");
    case Block::Complete: return QStringLiteral("读条已完成，付费时段已结束");
    case Block::MissingCost: return QStringLiteral("未提供本次费用");
    case Block::MissingBalance: return QStringLiteral("当前金币未知");
    case Block::Shortfall: return QStringLiteral("当前金币不足");
    }
    return QStringLiteral("条件未知");
}

// 资格已经通过时，余额不足或未知仍可展示报价，但不能据此直接提交。
bool canShowPrice(domain::ResourceBlock block)
{
    using Block = domain::ResourceBlock;
    return block == Block::None || block == Block::Shortfall || block == Block::MissingBalance;
}

QString funding(const domain::HeavyResources &resources, std::uint32_t costCoins)
{
    const auto difference = resources.shortfall(costCoins);
    if (!difference) {
        return QStringLiteral("当前金币未知");
    }
    if (*difference) {
        return QStringLiteral("还差 %1 金币").arg(*difference);
    }
    return QStringLiteral("余额可覆盖本次费用");
}

QString remoteHeal(const domain::HeavyResources &resources)
{
    using Block = domain::ResourceBlock;
    const auto block = resources.remoteHealBlock();
    // 回血比例和费用来自不同读数，费用未知时仍可说明当前可核对的比例。
    if (!canShowPrice(block) && block != Block::MissingCost) {
        return blockReason(block);
    }

    const auto price = resources.heal.price();
    const auto percent = resources.heal.percent();
    const auto quote = price ? QStringLiteral("需 %1 金币，%2").arg(*price).arg(funding(resources, *price))
                             : QStringLiteral("比赛剩余时间无效或未知，费用未知");
    auto effect = percent ? QStringLiteral("按当前基地血量，恢复上限的 %1%，不超过满血")
                            .arg(QString::number(*percent, 'g', 5))
                          : QStringLiteral("己方基地血量无效或未知，回血比例未知");
    if (const auto estimate = resources.healEstimate()) {
        effect += QStringLiteral("。按当前 %1/%2 试算，原可补 %3 点，封顶后可补 %4 点至 %5")
            .arg(*resources.dynamic->current_health).arg(*resources.maxHealth)
            .arg(estimate->nominal).arg(estimate->gain).arg(estimate->after);
    } else if (percent) {
        effect += QStringLiteral("。当前血量或上限缺失或异常，暂不估算点数");
    }
    return QStringLiteral("%1。%2。确认后 %3 秒生效，期间战亡则失效且不退金币。")
        .arg(quote, effect).arg(domain::RemoteHeal::delaySeconds);
}

QString remoteAmmo(const domain::HeavyResources &resources)
{
    using Ammo = domain::RemoteAmmo;
    const auto block = resources.remoteAmmoBlock();
    if (!canShowPrice(block)) {
        return blockReason(block);
    }
    return QStringLiteral("17 mm %1 发或 42 mm %2 发，每次 %3 金币，%4。成功后 %5 秒生效，剩余额度未知。")
        .arg(Ammo::smallRounds).arg(Ammo::largeRounds).arg(Ammo::price)
        .arg(funding(resources, Ammo::price)).arg(Ammo::delaySeconds);
}

QString paidRespawn(const domain::HeavyResources &resources)
{
    using Block = domain::ResourceBlock;
    const auto block = resources.paidRespawnBlock();
    if (!canShowPrice(block)) {
        return blockReason(block);
    }
    // 报价与规则复核值不同时，仍按实收金币数判断余额。
    const auto cost = *resources.respawn->gold_cost_for_respawn;
    const auto status = block == Block::None ? QStringLiteral("余额足够，复活以静态存活为准")
                                             : funding(resources, cost);
    auto text = QStringLiteral("需 %1 金币，%2").arg(cost).arg(status);
    const auto expected = resources.expectedRespawnPrice;
    if (!expected) {
        return text + QStringLiteral("。本局等级或比赛剩余时间不明，无法核对报价。");
    }
    text += QStringLiteral("。规则价 %1 金币，").arg(*expected);
    return text + (*expected == cost ? QStringLiteral("与实收相符。")
                                     : QStringLiteral("与实收不符，余额按实收价核对。"));
}

QString freeRespawn(const domain::HeavyResources &resources)
{
    const auto block = resources.freeRespawnBlock();
    auto text = block == domain::ResourceBlock::None
        ? QStringLiteral("同步条件满足，复活以静态存活为准")
        : blockReason(block);
    const auto left = resources.remainingProgress();
    if (!left || !*left) {
        return text;
    }

    // §5.3.2 只按服务器读条计算差额，演示规则速度，不根据经过时间代填当前进度。
    using Base = domain::BaseLogistics;
    text += QStringLiteral("，还差 %1 点。").arg(*left);
    if (resources.baseRespawnBoost == true) {
        return text + QStringLiteral("己方基地血量低于 %1，按规则每秒增加 %2 点。")
                          .arg(Base::respawnBoostThreshold).arg(Base::boostedProgressPerSecond);
    }
    if (resources.baseRespawnBoost == false) {
        return text + QStringLiteral("基地未触发加速，补给区状态未知。通常每秒 %1 点，在补给区增益点每秒 %2 点。")
                          .arg(Base::normalProgressPerSecond).arg(Base::boostedProgressPerSecond);
    }
    return text + QStringLiteral("基地血量与补给区状态待核对，加速情况未知。");
}

QVariantMap currentRespawn(const application::ClientSession &session,
                           const std::optional<domain::HeavyResources> &resources)
{
    using Action = domain::Operation;
    using Block = domain::ResourceBlock;
    if (!resources) {
        return {};
    }
    const bool paid = resources->paidRespawnBlock() == Block::None;
    if (!paid && resources->freeRespawnBlock() != Block::None) {
        return {};
    }
    const auto action = paid ? Action::ImmediateRespawn : Action::ConfirmRespawn;
    const auto coins = paid ? QString::number(*resources->respawn->gold_cost_for_respawn) : QString{};
    return {{QStringLiteral("key"), QString::fromLatin1(domain::operationSpec(action)->key)},
            {QStringLiteral("price"), coins},
            {QStringLiteral("title"), paid ? QStringLiteral("立即复活 · %1 金币").arg(coins)
                                            : QStringLiteral("免费复活")},
            {QStringLiteral("error"), session.operationAccessError(action)}};
}

domain::AmmoOrder ordinaryOrder(int calibreMm, const QString &rounds, const QString &teamRoundsLeft,
                                bool fieldConfirmed)
{
    return {calibreMm, decimalInput(rounds).value_or(0), decimalInput(teamRoundsLeft), fieldConfirmed};
}

domain::AmmoOrder remoteOrder(int calibreMm, const QString &teamRoundsLeft)
{
    return {calibreMm, domain::RemoteAmmo::roundsFor(calibreMm).value_or(0),
            decimalInput(teamRoundsLeft), false, domain::AmmoOrder::Method::Remote};
}

} // namespace

QVariantMap ClientViewModel::reviewRemoteAmmo(int calibreMm, const QString &teamRoundsLeft) const
{
    const auto order = remoteOrder(calibreMm, teamRoundsLeft);
    const auto error = session_.checkAmmoExchange(draftContext_.toULongLong(), order);
    if (!error.isEmpty()) {
        return {{QStringLiteral("error"), error}};
    }
    return {{QStringLiteral("context"), draftContext_},
            {QStringLiteral("calibreMm"), calibreMm},
            {QStringLiteral("teamRoundsLeft"), teamRoundsLeft},
            {QStringLiteral("rounds"), order.rounds},
            {QStringLiteral("coins"), domain::RemoteAmmo::price}};
}

QString ClientViewModel::requestRemoteAmmo(const QString &context, int calibreMm, const QString &teamRoundsLeft)
{
    return session_.exchangeAmmo(context.toULongLong(), remoteOrder(calibreMm, teamRoundsLeft));
}

QVariantMap ClientViewModel::reviewRemoteHeal() const
{
    const auto resources = session_.heavyResources();
    const auto coins = resources ? resources->heal.price() : std::nullopt;
    if (!coins) {
        return {{QStringLiteral("error"), QStringLiteral("请等待有效重装身份和本局比赛倒计时。")}};
    }
    const auto error = session_.checkRemoteHeal(draftContext_.toULongLong(), *coins);
    if (!error.isEmpty()) {
        return {{QStringLiteral("error"), error}};
    }
    // 与费用使用同一次快照，估算只供核对，不能按预估点数覆盖实收血量。
    QVariantMap review{
        {QStringLiteral("context"), draftContext_},
        {QStringLiteral("coins"), QString::number(*coins)},
        {QStringLiteral("delaySeconds"), domain::RemoteHeal::delaySeconds}
    };
    if (const auto percent = resources->heal.percent()) {
        review.insert(QStringLiteral("percent"), QString::number(*percent, 'g', 5));
    }
    if (const auto estimate = resources->healEstimate()) {
        review.insert(QStringLiteral("gain"), estimate->gain);
        review.insert(QStringLiteral("after"), estimate->after);
    }
    return review;
}

QString ClientViewModel::requestRemoteHeal(const QString &context, const QString &coins)
{
    bool ok = false;
    const auto price = coins.toUInt(&ok);
    if (!ok || QString::number(price) != coins) {
        return QStringLiteral("请重新核对本次远程回血费用。");
    }
    return session_.requestRemoteHeal(context.toULongLong(), price);
}

QString ClientViewModel::requestRespawn(const QString &context, const QString &key, const QString &coins)
{
    const auto *spec = domain::operationForKey(key.toStdString());
    if (!spec) {
        return QStringLiteral("未知复活操作。");
    }
    std::optional<quint32> price;
    if (!coins.isEmpty()) {
        bool ok = false;
        price = coins.toUInt(&ok);
        if (!ok || QString::number(*price) != coins) {
            return QStringLiteral("请重新核对本次实收报价。");
        }
    }
    return session_.requestRespawn(context.toULongLong(), spec->action, price);
}

void ClientViewModel::refreshHeavyResources()
{
    // 同一次刷新只取一份资源快照。各属性独立通知，避免余额变化重建全部操作项。
    const auto resources = heavySeat() ? session_.heavyResources() : std::nullopt;
    const auto update = [this](QString &current, const QString &next, void (ClientViewModel::*changed)()) {
        if (current != next) {
            current = next;
            (this->*changed)();
        }
    };
    const auto offer = currentRespawn(session_, resources);
    if (respawnOffer_ != offer) {
        respawnOffer_ = offer;
        emit respawnOfferChanged();
    }
    update(freeRespawnText_, resources ? freeRespawn(*resources) : QString{}, &ClientViewModel::freeRespawnChanged);
    update(paidRespawnText_, resources ? paidRespawn(*resources) : QString{}, &ClientViewModel::paidRespawnChanged);
    update(remoteAmmoText_, resources ? remoteAmmo(*resources) : QString{}, &ClientViewModel::remoteAmmoChanged);
    update(remoteHealText_, resources ? remoteHeal(*resources) : QString{}, &ClientViewModel::remoteHealChanged);
    const auto balance = resources && resources->balance ? QString::number(*resources->balance) : QStringLiteral("未知");
    update(heavyBalance_, balance, &ClientViewModel::heavyBalanceChanged);
}

QString ClientViewModel::checkAmmoExchange(int calibreMm, const QString &roundsText) const
{
    const auto resources = session_.heavyResources();
    if (!heavySeat() || !resources) {
        return QStringLiteral("请等待有效重装身份。");
    }
    const auto rule = domain::ordinaryAmmo(calibreMm);
    if (!rule) {
        return QStringLiteral("未知口径。");
    }

    const auto rounds = decimalInput(roundsText).value_or(0);
    if (rounds == 0) {
        return QStringLiteral("请填写有效的正整数发数。");
    }
    if (rounds > rule->teamCap) {
        return QStringLiteral("已超过 %1 mm 全队兑换上限 %2 发。").arg(calibreMm).arg(rule->teamCap);
    }
    const auto price = rule->price(rounds);
    if (!price) {
        return QStringLiteral("%1 mm 普通兑换须为 %2 发的整数倍。").arg(calibreMm).arg(rule->unit);
    }
    return QStringLiteral("%1 mm 普通兑换 %2 发需 %3 金币，%4。全队上限 %5 发，余量须人工核实。")
        .arg(calibreMm).arg(rounds).arg(*price).arg(funding(*resources, *price)).arg(rule->teamCap);
}

QString ClientViewModel::verifyAmmoExchange(int calibreMm, const QString &rounds,
                                            const QString &teamRoundsLeft) const
{
    return session_.checkAmmoExchange(draftContext_.toULongLong(),
                                      ordinaryOrder(calibreMm, rounds, teamRoundsLeft, true));
}

QString ClientViewModel::requestAmmoExchange(const QString &context, int calibreMm, const QString &rounds,
                                             const QString &teamRoundsLeft, bool fieldConfirmed)
{
    return session_.exchangeAmmo(context.toULongLong(),
                                 ordinaryOrder(calibreMm, rounds, teamRoundsLeft, fieldConfirmed));
}

} // namespace rm27::presentation
