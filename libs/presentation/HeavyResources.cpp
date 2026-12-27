#include "ClientViewModel.h"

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
    const auto status = block == Block::None ? QStringLiteral("余额足够，未发送，仍待静态存活确认")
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
        ? QStringLiteral("同步条件满足，未发送，仍待静态存活确认")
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

} // namespace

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
    update(freeRespawnText_, resources ? freeRespawn(*resources) : QString{}, &ClientViewModel::freeRespawnChanged);
    update(paidRespawnText_, resources ? paidRespawn(*resources) : QString{}, &ClientViewModel::paidRespawnChanged);
    update(remoteAmmoText_, resources ? remoteAmmo(*resources) : QString{}, &ClientViewModel::remoteAmmoChanged);
    update(remoteHealText_, resources ? remoteHeal(*resources) : QString{}, &ClientViewModel::remoteHealChanged);
    const auto balance = resources && resources->balance ? QString::number(*resources->balance) : QStringLiteral("未知");
    update(heavyBalance_, balance, &ClientViewModel::heavyBalanceChanged);
}

QString ClientViewModel::launcherCondition() const
{
    const auto progress = session_.assemblyProgress();
    if (!progress) return {};
    const auto &check = progress->launcher;
    const auto level = !check.levelThree ? QStringLiteral("完成情况未知")
                     : *check.levelThree ? QStringLiteral("已完成") : QStringLiteral("尚未完成");
    const auto missing = check.moduleStale ? QStringLiteral("已过期") : QStringLiteral("未收到");
    const auto permission = !check.permission ? missing
                          : *check.permission ? QStringLiteral("已获得") : QStringLiteral("未获得");
    auto speed = missing;
    if (check.speedMonitor) {
        switch (*check.speedMonitor) {
        case 0: speed = QStringLiteral("离线"); break;
        case 1: speed = QStringLiteral("在线"); break;
        case 2: speed = QStringLiteral("安装不规范，视为离线"); break;
        default: speed = QStringLiteral("未知值 %1").arg(*check.speedMonitor); break;
        }
    }
    auto text = QStringLiteral("42 mm 发射机构 · 三级装配%1，安装权限%2，测速模块%3。")
                    .arg(level, permission, speed);
    if (check.permissionMismatch())
        text += QStringLiteral("装配条件与实收权限不一致，请核对裁判系统。");
    text += check.installationNotice ? QStringLiteral("本局收到安装成功通知，归属未知。")
                                     : QStringLiteral("本局未收到安装成功通知。");
    return text + QStringLiteral("本机安装结果待确认。");
}

QString ClientViewModel::heavyBuffText() const
{
    if (!heavySeat() || !session_.draftGeneration()) return {};
    const auto &buffs = session_.basicState().buffs;
    QStringList lines;
    const auto seconds = [](std::optional<std::uint32_t> value) {
        return value ? QStringLiteral("%1 秒").arg(*value) : QStringLiteral("未提供");
    };
    const auto append = [&](const domain::BuffReading &reading) {
        if (!reading.sample.value) return;
        const auto &report = *reading.sample.value;
        const auto type = report.buff_type.value_or(0);
        QString label;
        switch (type) {
        case 1: label = QStringLiteral("攻击"); break;
        case 2: label = report.buff_level.value_or(0) < 0 ? QStringLiteral("防御（易伤）") : QStringLiteral("防御"); break;
        case 3: label = QStringLiteral("热量冷却增量"); break;
        case 4: label = QStringLiteral("底盘功率"); break;
        case 5: label = QStringLiteral("回血"); break;
        case 6: return; // Already listed alongside the exchange calculator.
        case 7: label = QStringLiteral("地形跨越（预备）"); break;
        default: label = report.buff_type ? QStringLiteral("未知增益 %1").arg(type) : QStringLiteral("增益类型未提供");
        }
        QString value = QStringLiteral("未提供");
        if (report.buff_level) {
            value = QString::number(*report.buff_level);
            if (type == 3) value += QStringLiteral("/s");
            else if (type == 1 || type == 2 || type == 4 || type == 5) value += QLatin1Char('%');
        }
        QString row = QStringLiteral("%1 %2 · 上报剩余 %3，最大 %4")
            .arg(label, value, seconds(report.buff_left_time), seconds(report.buff_max_time));
        if (reading.sample.stale) row = QStringLiteral("同步超时 · ") + row;
        else if (reading.remainingSeconds) {
            row += *reading.remainingSeconds ? QStringLiteral(" · 预计还剩 %1 秒").arg(*reading.remainingSeconds)
                                             : QStringLiteral(" · 本地估时已到，等待同步");
        }
        lines.append(row);
    };
    for (const auto &reading : buffs.byType) append(reading);
    append(buffs.other);
    return lines.join(QLatin1Char('\n'));
}

QString ClientViewModel::exchangeBuffText() const
{
    if (!heavySeat() || !session_.draftGeneration()) return {};
    const auto &reading = session_.basicState().exchangeBuff();
    const auto &sample = reading.sample;
    const auto title = QStringLiteral("允许发弹量兑换增益 · ");
    if (!sample.value) return title + QStringLiteral("未收到本机上报");
    if (sample.stale) return title + QStringLiteral("数据已过期，等待新上报");

    const auto &buff = *sample.value;
    const auto seconds = [](std::optional<std::uint32_t> raw) {
        return raw ? QStringLiteral("%1 秒").arg(*raw) : QStringLiteral("未提供");
    };
    auto text = title + QStringLiteral("上报值 %1，剩余 %2，最大剩余 %3")
        .arg(buff.buff_level ? QString::number(*buff.buff_level) : QStringLiteral("未提供"),
             seconds(buff.buff_left_time), seconds(buff.buff_max_time));
    if (reading.remainingSeconds) {
        text += *reading.remainingSeconds == 0 ? QStringLiteral(" · 本地估时已到，等待同步")
                                               : QStringLiteral(" · 预计还剩 %1 秒").arg(*reading.remainingSeconds);
    }
    return text;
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

    const auto text = roundsText.trimmed();
    for (const auto digit : text) {
        if (digit < QLatin1Char('0') || digit > QLatin1Char('9')) {
            return QStringLiteral("发数请填正整数。");
        }
    }
    bool parsed = false;
    const auto rounds = text.toUInt(&parsed, 10);
    if (!parsed || !rounds) {
        return QStringLiteral("请填写有效的正整数发数。");
    }
    if (rounds > rule->teamCap) {
        return QStringLiteral("已超过 %1 mm 全队兑换上限 %2 发。").arg(calibreMm).arg(rule->teamCap);
    }
    const auto price = rule->price(rounds);
    if (!price) {
        return QStringLiteral("%1 mm 普通兑换须为 %2 发的整数倍。").arg(calibreMm).arg(rule->unit);
    }
    return QStringLiteral("%1 mm 普通兑换 %2 发需 %3 金币，%4。全队上限 %5 发，剩余额度未知。")
        .arg(calibreMm).arg(rounds).arg(*price).arg(funding(*resources, *price)).arg(rule->teamCap);
}

} // namespace rm27::presentation
