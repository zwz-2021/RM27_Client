#include "BasicCodec.h"
#include "DownlinkValidation.h"
#include "EventValidation.h"
#include "MapFields.h"
#include "MatchFields.h"
#include "ReportFields.h"
#include "RobotFields.h"
#include "SeatFields.h"
#include "WireValidation.h"
#include "rm27_base.pb.h"

#include <google/protobuf/descriptor.h>
#include <array>
#include <type_traits>

namespace rm27::protocol {
namespace {

using detail::fromWire;
using detail::toWire;

// 先校验可避免为过长数组或字节串分配内存。其余保持原先的首条报错顺序。
enum class FieldCheck { GeneratedOnly, BeforeParse, AfterParse };

struct FieldRange {
    FieldCheck order = FieldCheck::GeneratedOnly;
    int first = 0;
    int last = 0;
};

struct Downlink {
    TopicContract contract;
    FieldRange fields;
    DecodeResult (*parse)(const QByteArray &, FieldRange);
};

template<class Wire>
QString checkDownlinkFields(const QByteArray &payload, FieldRange fields)
{
    if constexpr (std::is_same_v<Wire, wire::RobotDynamicStatus>) {
        // 动态状态包含保留字段，编号不连续，单独指定前面的已核对字段。
        return detail::validateWireFields(payload, *Wire::descriptor(), fields.first, fields.last,
            {Wire::kCurrentHealthFieldNumber, Wire::kCurrentHeatFieldNumber, Wire::kLastProjectileFireRateFieldNumber});
    }
    return detail::validateWireFields(payload, *Wire::descriptor(), fields.first, fields.last);
}

template<class Wire>
QString checkParsedMessage(const Wire &message, const QByteArray &payload)
{
    if constexpr (std::is_same_v<Wire, wire::Event>) {
        return detail::checkEventFields(message, payload);
    } else if constexpr (std::is_same_v<Wire, wire::GlobalSpecialMechanism>) {
        // 领域模型逐项配对，转换前先保证两组下标都有效。
        if (message.mechanism_id_size() != message.mechanism_time_sec_size()) {
            return QStringLiteral("机制编号与时间的数组长度不一致。");
        }
    }
    return {};
}

template<class Wire>
DecodeResult parseDownlink(const QByteArray &payload, FieldRange fields)
{
    if (fields.order == FieldCheck::BeforeParse) {
        const auto error = checkDownlinkFields<Wire>(payload, fields);
        if (!error.isEmpty()) {
            return {std::nullopt, error};
        }
    }
    Wire message;
    if (!message.ParseFromArray(payload.constData(), static_cast<int>(payload.size()))) {
        return {std::nullopt, QStringLiteral("Protobuf 负载不完整或格式错误。")};
    }
    if (fields.order == FieldCheck::AfterParse) {
        const auto error = checkDownlinkFields<Wire>(payload, fields);
        if (!error.isEmpty()) {
            return {std::nullopt, error};
        }
    }
    const auto fieldError = checkParsedMessage(message, payload);
    if (!fieldError.isEmpty()) {
        return {std::nullopt, fieldError};
    }
    domain::BasicMessage result = fromWire(message);
    const auto error = detail::validateDownlink(result);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    return {std::move(result), {}};
}

template<class Wire>
Downlink downlink(int frequencyHz, FieldRange fields = {})
{
    // 表 2-1 下行主题等于消息短名。持有名称副本，避免依赖描述符视图的存活期。
    constexpr int maximumQos = 1;
    static const std::string name(Wire::descriptor()->name());
    return {{name.c_str(), frequencyHz, maximumQos}, fields, &parseDownlink<Wire>};
}

const Downlink *findDownlink(const QString &topic)
{
    using namespace wire;
    static const std::array entries{
        downlink<GameStatus>(5, {FieldCheck::AfterParse,
            GameStatus::kCurrentRoundFieldNumber, GameStatus::kEndReasonFieldNumber}),
        downlink<GlobalUnitStatus>(1, {FieldCheck::AfterParse,
            GlobalUnitStatus::kBaseHealthFieldNumber, GlobalUnitStatus::kTotalCPEnemyFieldNumber}),
        downlink<GlobalLogisticsStatus>(1, {FieldCheck::AfterParse,
            GlobalLogisticsStatus::kRemainingEconomyFieldNumber, GlobalLogisticsStatus::kEncryptionLevelFieldNumber}),
        downlink<RobotStaticStatus>(1, {FieldCheck::AfterParse,
            RobotStaticStatus::kConnectionStateFieldNumber, RobotStaticStatus::kMaxChassisEnergyFieldNumber}),
        downlink<RobotDynamicStatus>(10, {FieldCheck::AfterParse,
            RobotDynamicStatus::kCurrentBufferEnergyFieldNumber, RobotDynamicStatus::kCanRemoteAmmoFieldNumber}),
        // 生成解析器会把越界整数截窄，也可能用后值覆盖错码。业务判断前逐次核对线上值。
        downlink<RobotModuleStatus>(1, {FieldCheck::AfterParse,
            RobotModuleStatus::kPowerManagerFieldNumber, RobotModuleStatus::kModular42MmFieldNumber}),
        downlink<RobotInjuryStat>(1, {FieldCheck::AfterParse,
            RobotInjuryStat::kTotalDamageFieldNumber, RobotInjuryStat::kKillerIdFieldNumber}),
        downlink<RobotRespawnStatus>(1, {FieldCheck::AfterParse,
            RobotRespawnStatus::kIsPendingRespawnFieldNumber, RobotRespawnStatus::kCanPayForRespawnFieldNumber}),
        downlink<GlobalSpecialMechanism>(1, {FieldCheck::AfterParse,
            GlobalSpecialMechanism::kMechanismIdFieldNumber, GlobalSpecialMechanism::kMechanismTimeSecFieldNumber}),
        downlink<Event>(0),
        downlink<RobotPosition>(1, {FieldCheck::AfterParse,
            RobotPosition::kXFieldNumber, RobotPosition::kRobotIdFieldNumber}),
        // 增益获得时立即触发，持续期间按 1 Hz 更新。
        downlink<Buff>(1, {FieldCheck::AfterParse,
            Buff::kRobotIdFieldNumber, Buff::kBuffLeftTimeFieldNumber}),
        downlink<PenaltyInfo>(0, {FieldCheck::AfterParse,
            PenaltyInfo::kPenaltyTypeFieldNumber, PenaltyInfo::kTotalPenaltyNumFieldNumber}),
        downlink<RobotPathPlanInfo>(0, {FieldCheck::BeforeParse,
            RobotPathPlanInfo::kIntentionFieldNumber, RobotPathPlanInfo::kSenderIdFieldNumber}),
        downlink<MapClickInfo>(0, {FieldCheck::BeforeParse,
            MapClickInfo::kIsSendAllFieldNumber, MapClickInfo::kMapYFieldNumber}),
        downlink<RadarInfoToClient>(0, {FieldCheck::BeforeParse,
            RadarInfoToClient::kRobotInfoFieldNumber, RadarInfoToClient::kRobotInfoFieldNumber}),
        downlink<CustomByteBlock>(50, {FieldCheck::BeforeParse,
            CustomByteBlock::kDataFieldNumber, CustomByteBlock::kDataFieldNumber}),
        downlink<RuneStatusSync>(1, {FieldCheck::BeforeParse,
            RuneStatusSync::kRuneStatusFieldNumber, RuneStatusSync::kAverageRingsFieldNumber}),
        downlink<TechCoreMotionStateSync>(1, {FieldCheck::BeforeParse,
            TechCoreMotionStateSync::kMaximumDifficultyLevelFieldNumber, TechCoreMotionStateSync::kRemainTimeStepFieldNumber}),
        downlink<RobotPerformanceSelectionSync>(1, {FieldCheck::BeforeParse,
            RobotPerformanceSelectionSync::kShooterFieldNumber, RobotPerformanceSelectionSync::kSentryControlFieldNumber}),
        downlink<SentryStatusSync>(1, {FieldCheck::BeforeParse,
            SentryStatusSync::kPostureIdFieldNumber, SentryStatusSync::kIsPoweredFieldNumber}),
        downlink<SentryCtrlResult>(0, {FieldCheck::BeforeParse,
            SentryCtrlResult::kCommandIdFieldNumber, SentryCtrlResult::kResultCodeFieldNumber}),
        downlink<DartSelectTargetStatusSync>(1, {FieldCheck::BeforeParse,
            DartSelectTargetStatusSync::kTargetIdFieldNumber, DartSelectTargetStatusSync::kOpenFieldNumber}),
    };
    static_assert(entries.size() == std::variant_size_v<domain::BasicMessage>);
    for (const auto &entry : entries) {
        if (topic == QLatin1String(entry.contract.name)) {
            return &entry;
        }
    }
    return nullptr;
}

} // namespace

const TopicContract *contractFor(const QString &topic)
{
    const auto *entry = findDownlink(topic);
    return entry ? &entry->contract : nullptr;
}

DecodeResult decode(const QString &topic, const QByteArray &payload)
{
    const auto *entry = findDownlink(topic);
    if (!entry) {
        return {std::nullopt, QStringLiteral("不支持的下行主题：%1").arg(topic)};
    }
    if (payload.size() > detail::maxLocalPayloadBytes) {
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    }
    return entry->parse(payload, entry->fields);
}

EncodeResult encode(const domain::BasicMessage &message)
{
    const auto error = detail::validateDownlink(message);
    if (!error.isEmpty()) {
        return {{}, {}, error};
    }
    return std::visit([](const auto &value) -> EncodeResult {
        const auto packet = toWire(value);
        std::string bytes;
        if (!packet.SerializeToString(&bytes)) {
            return {{}, {}, QStringLiteral("Protobuf 编码失败。")};
        }
        const auto topic = QString::fromStdString(packet.GetDescriptor()->name());
        return {topic, QByteArray::fromStdString(bytes), {}};
    }, message);
}

} // namespace rm27::protocol
