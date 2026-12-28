#include "ClientSession.h"

#include "SampleFreshness.h"
#include "protocol/CommonCommandCodec.h"

namespace rm27::application {
namespace {

using Action = domain::Operation;

// 先由 ordinaryAmmo 确认口径，按口径分别检查许可，不能把 17 mm 授权用于 42 mm。
Action exchangeAction(const domain::AmmoOrder &order)
{
    if (order.method == domain::AmmoOrder::Method::Remote) {
        return order.calibreMm == 17 ? Action::RemoteAmmo17mm : Action::RemoteAmmo42mm;
    }
    return order.calibreMm == 17 ? Action::Exchange17mm : Action::Exchange42mm;
}

protocol::EncodeResult encodeAmmo(const domain::AmmoOrder &order)
{
    if (order.method == domain::AmmoOrder::Method::Remote) {
        return order.calibreMm == 17 ? protocol::encodeRemoteAmmo17mm() : protocol::encodeRemoteAmmo42mm();
    }
    return order.calibreMm == 17
        ? protocol::encodeExchange17mm(order.rounds)
        : protocol::encodeExchange42mm(order.rounds);
}

} // namespace

bool ClientSession::hasCurrentExchangeBuff() const
{
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs || !exchangeBuffLife_ || exchangeBuffLife_ != lifeGeneration_) {
        return false;
    }

    // §2.2.14 同一类型按本机最近上报判断时效。零秒或省略没有明确失效语义，
    // 仅对正时长检查估时截止。现场仍须逐单核实可兑换的增益点。
    auto reading = basicState_.exchangeBuff();
    refreshBuff(reading, *nowMs);
    return reading.sample.value && !reading.sample.stale && reading.remainingSeconds != 0;
}

bool ClientSession::awaitingAmmo() const
{
    return pendingAmmo_ && commandStatus(pendingAmmo_->action).observation == CommandObservation::Waiting;
}

QString ClientSession::checkAmmoExchange(quint64 generation, const domain::AmmoOrder &order) const
{
    const auto rule = domain::ordinaryAmmo(order.calibreMm);
    if (!rule) {
        return QStringLiteral("请选择 17 mm 或 42 mm。");
    }
    if (const auto error = commandPrerequisiteError(exchangeAction(order), generation); !error.isEmpty()) {
        return error;
    }
    if (awaitingAmmo()) {
        return QStringLiteral("已提交发弹量请求，请先核对本次到账。");
    }
    const auto cost = order.price();
    if (!cost) {
        return QStringLiteral("请核对发数、最小兑换单位和全队上限。");
    }
    if (!order.withinQuota()) {
        return QStringLiteral("请核对本局该口径的全队剩余额度，单位为发。");
    }
    const auto resources = heavyResources();
    if (!resources || resources->activeRobotBlock() != domain::ResourceBlock::None) {
        return QStringLiteral("需确认当前重装在场、在线并存活。");
    }
    if (order.method == domain::AmmoOrder::Method::Remote) {
        if (resources->remoteAmmoBlock() != domain::ResourceBlock::None) {
            return QStringLiteral("请核对本机脱战状态、远程补弹许可与本方余额。");
        }
    } else {
        if (!order.fieldConfirmed || !hasCurrentExchangeBuff()) {
            return QStringLiteral("请核实当前增益点可兑换，并等待本机有效的 6 类增益同步。");
        }
        if (resources->paymentBlock(cost) != domain::ResourceBlock::None) {
            return QStringLiteral("后勤余额不足或未同步。");
        }
    }
    if (!resources->dynamic || !resources->dynamic->remaining_ammo) {
        return QStringLiteral("请等待本机剩余允许发弹量同步。");
    }
    return {};
}

QString ClientSession::exchangeAmmo(quint64 generation, const domain::AmmoOrder &order)
{
    if (const auto error = checkAmmoExchange(generation, order); !error.isEmpty()) {
        return error;
    }
    const auto action = exchangeAction(order);
    const auto before = *basicState_.robotDynamic.value->remaining_ammo;
    const auto error = submitCommand(action, encodeAmmo(order));
    if (error.isEmpty()) {
        pendingAmmo_ = PendingAmmo{action, lifeGeneration_, before, order.rounds};
    }
    return error;
}

void ClientSession::observeAmmo(const domain::RobotDynamicData &report, qint64 receivedAtMs)
{
    if (!pendingAmmo_ || pendingAmmo_->life != lifeGeneration_ || !report.remaining_ammo) {
        return;
    }
    const auto &order = *pendingAmmo_;
    // 单机读数不分口径，也没有请求号。射击或其他补给可能同时改变余量，不据此反算消费。
    const auto after = *report.remaining_ammo;
    if (after < order.previousRounds || after - order.previousRounds != order.requestedRounds) {
        return;
    }
    const auto detail = QStringLiteral("实收允许发弹量从 %1 增至 %2 发，归属待核。")
                            .arg(order.previousRounds).arg(after);
    observeCommand(order.action, receivedAtMs, detail);
    // 远程兑换在六秒内出现相同增量仍须继续等，不能让早到的其他补给解除串行限制。
    if (!awaitingAmmo()) {
        pendingAmmo_.reset();
    }
}

} // namespace rm27::application
