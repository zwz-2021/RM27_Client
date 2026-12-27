#include "BasicCodec.h"
#include "EventValidation.h"
#include "MatchFields.h"
#include "PerformanceFields.h"
#include "RobotFields.h"
#include "WireValidation.h"
#include "rm27_base.pb.h"

#include <google/protobuf/descriptor.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <type_traits>

namespace rm27::protocol {
namespace {

using detail::fromWire;
using detail::toWire;

domain::EventData fromWire(const wire::Event &source)
{
    domain::EventData result;
    if (source.has_event_id()) result.event_id = source.event_id();
    if (source.has_param()) result.param = source.param();
    return result;
}

wire::Event toWire(const domain::EventData &source)
{
    wire::Event result;
    if (source.event_id) result.set_event_id(*source.event_id);
    if (source.param) result.set_param(*source.param);
    return result;
}

domain::TechCoreMotionStateSync fromWire(const wire::TechCoreMotionStateSync &source)
{
    domain::TechCoreMotionStateSync result;
    if (source.has_maximum_difficulty_level()) result.maximum_difficulty_level = source.maximum_difficulty_level();
    if (source.has_basic_state()) result.basic_state = source.basic_state();
    if (source.has_putin_state()) result.putin_state = source.putin_state();
    if (source.has_move_state()) result.move_state = source.move_state();
    if (source.has_rotate_state()) result.rotate_state = source.rotate_state();
    if (source.has_enemy_core_status()) result.enemy_core_status = source.enemy_core_status();
    if (source.has_remain_time_all()) result.remain_time_all = source.remain_time_all();
    if (source.has_remain_time_step()) result.remain_time_step = source.remain_time_step();
    return result;
}

wire::TechCoreMotionStateSync toWire(const domain::TechCoreMotionStateSync &source)
{
    wire::TechCoreMotionStateSync result;
    if (source.maximum_difficulty_level) result.set_maximum_difficulty_level(*source.maximum_difficulty_level);
    if (source.basic_state) result.set_basic_state(*source.basic_state);
    if (source.putin_state) result.set_putin_state(*source.putin_state);
    if (source.move_state) result.set_move_state(*source.move_state);
    if (source.rotate_state) result.set_rotate_state(*source.rotate_state);
    if (source.enemy_core_status) result.set_enemy_core_status(*source.enemy_core_status);
    if (source.remain_time_all) result.set_remain_time_all(*source.remain_time_all);
    if (source.remain_time_step) result.set_remain_time_step(*source.remain_time_step);
    return result;
}

// §§2.2.23–24 share fields. The topic and message type determine the direction.
domain::RobotPerformanceSelectionSync fromWire(const wire::RobotPerformanceSelectionSync &source)
{
    return detail::performanceFields<domain::RobotPerformanceSelectionSync>(source);
}

wire::RobotPerformanceSelectionSync toWire(const domain::RobotPerformanceSelectionSync &source)
{
    return detail::performanceWire<wire::RobotPerformanceSelectionSync>(source);
}

domain::RobotPosition fromWire(const wire::RobotPosition &wirePosition)
{
    domain::RobotPosition position;
    if (wirePosition.has_x()) position.x = wirePosition.x();
    if (wirePosition.has_y()) position.y = wirePosition.y();
    if (wirePosition.has_z()) position.z = wirePosition.z();
    if (wirePosition.has_yaw()) position.yaw = wirePosition.yaw();
    if (wirePosition.has_robot_id()) position.robot_id = wirePosition.robot_id();
    return position;
}

wire::RobotPosition toWire(const domain::RobotPosition &position)
{
    wire::RobotPosition report;
    if (position.x) report.set_x(*position.x);
    if (position.y) report.set_y(*position.y);
    if (position.z) report.set_z(*position.z);
    if (position.yaw) report.set_yaw(*position.yaw);
    if (position.robot_id) report.set_robot_id(*position.robot_id);
    return report;
}

domain::Buff fromWire(const wire::Buff &message)
{
    domain::Buff buff;
    if (message.has_robot_id()) buff.robot_id = message.robot_id();
    if (message.has_buff_type()) buff.buff_type = message.buff_type();
    if (message.has_buff_level()) buff.buff_level = message.buff_level();
    if (message.has_buff_max_time()) buff.buff_max_time = message.buff_max_time();
    if (message.has_buff_left_time()) buff.buff_left_time = message.buff_left_time();
    return buff;
}

wire::Buff toWire(const domain::Buff &buff)
{
    wire::Buff message;
    if (buff.robot_id) message.set_robot_id(*buff.robot_id);
    if (buff.buff_type) message.set_buff_type(*buff.buff_type);
    if (buff.buff_level) message.set_buff_level(*buff.buff_level);
    if (buff.buff_max_time) message.set_buff_max_time(*buff.buff_max_time);
    if (buff.buff_left_time) message.set_buff_left_time(*buff.buff_left_time);
    return message;
}

domain::PenaltyInfo fromWire(const wire::PenaltyInfo &message)
{
    domain::PenaltyInfo notice;
    if (message.has_penalty_type()) notice.penalty_type = message.penalty_type();
    if (message.has_penalty_effect_sec()) notice.penalty_effect_sec = message.penalty_effect_sec();
    if (message.has_total_penalty_num()) notice.total_penalty_num = message.total_penalty_num();
    return notice;
}

wire::PenaltyInfo toWire(const domain::PenaltyInfo &notice)
{
    wire::PenaltyInfo message;
    if (notice.penalty_type) message.set_penalty_type(*notice.penalty_type);
    if (notice.penalty_effect_sec) message.set_penalty_effect_sec(*notice.penalty_effect_sec);
    if (notice.total_penalty_num) message.set_total_penalty_num(*notice.total_penalty_num);
    return message;
}

domain::CustomByteBlock fromWire(const wire::CustomByteBlock &message)
{
    domain::CustomByteBlock block;
    if (message.has_data()) block.data = message.data();
    return block;
}

wire::CustomByteBlock toWire(const domain::CustomByteBlock &block)
{
    wire::CustomByteBlock message;
    if (block.data) message.set_data(*block.data);
    return message;
}

domain::SentryStatusSync fromWire(const wire::SentryStatusSync &source)
{
    domain::SentryStatusSync result;
    if (source.has_posture_id()) result.posture_id = source.posture_id();
    if (source.has_is_weakened()) result.is_weakened = source.is_weakened();
    if (source.has_is_powered()) result.is_powered = source.is_powered();
    return result;
}

wire::SentryStatusSync toWire(const domain::SentryStatusSync &source)
{
    wire::SentryStatusSync result;
    if (source.posture_id) result.set_posture_id(*source.posture_id);
    if (source.is_weakened) result.set_is_weakened(*source.is_weakened);
    if (source.is_powered) result.set_is_powered(*source.is_powered);
    return result;
}

domain::DartSelectTargetStatusSync fromWire(const wire::DartSelectTargetStatusSync &source)
{
    domain::DartSelectTargetStatusSync result;
    if (source.has_target_id()) result.target_id = source.target_id();
    if (source.has_open()) result.open = source.open();
    return result;
}

wire::DartSelectTargetStatusSync toWire(const domain::DartSelectTargetStatusSync &source)
{
    wire::DartSelectTargetStatusSync result;
    if (source.target_id) result.set_target_id(*source.target_id);
    if (source.open) result.set_open(*source.open);
    return result;
}

domain::SentryCtrlResult fromWire(const wire::SentryCtrlResult &source)
{
    domain::SentryCtrlResult result;
    if (source.has_command_id()) result.command_id = source.command_id();
    if (source.has_result_code()) result.result_code = source.result_code();
    return result;
}

wire::SentryCtrlResult toWire(const domain::SentryCtrlResult &source)
{
    wire::SentryCtrlResult result;
    if (source.command_id) result.set_command_id(*source.command_id);
    if (source.result_code) result.set_result_code(*source.result_code);
    return result;
}

domain::RuneStatusSync fromWire(const wire::RuneStatusSync &source)
{
    domain::RuneStatusSync result;
    if (source.has_rune_status()) result.rune_status = source.rune_status();
    if (source.has_activated_arms()) result.activated_arms = source.activated_arms();
    if (source.has_average_rings()) result.average_rings = source.average_rings();
    return result;
}

wire::RuneStatusSync toWire(const domain::RuneStatusSync &source)
{
    wire::RuneStatusSync result;
    if (source.rune_status) result.set_rune_status(*source.rune_status);
    if (source.activated_arms) result.set_activated_arms(*source.activated_arms);
    if (source.average_rings) result.set_average_rings(*source.average_rings);
    return result;
}

QString validate(const domain::BasicMessage &message)
{
    return std::visit([](const auto &value) -> QString {
        using T = std::decay_t<decltype(value)>;
        if constexpr (std::is_same_v<T, domain::GlobalUnitData>) {
            if (!value.robot_health.empty() && value.robot_health.size() != domain::healthSlots.size()) {
                return QStringLiteral("robot_health 必须为空或为协议规定的 8 项。");
            }
            if (!value.robot_bullets.empty() && value.robot_bullets.size() != domain::bulletSlots.size()) {
                return QStringLiteral("robot_bullets 必须为空或为 P-002 规定的己方四项。");
            }
        } else if constexpr (std::is_same_v<T, domain::PenaltyInfo>) {
            if (value.penalty_type.value_or(0) < 1 || *value.penalty_type > 6)
                return QStringLiteral("PenaltyInfo 判罚类型须为 1 至 6。");
        } else if constexpr (std::is_same_v<T, domain::CustomByteBlock>) {
            if (value.data && value.data->size() > domain::CustomByteBlock::maxDataBytes)
                return detail::byteBlockSizeError();
        } else if constexpr (std::is_same_v<T, domain::EventData>) {
            return detail::validateEvent(value);
        } else if constexpr (std::is_same_v<T, domain::RobotStaticData>) {
            if (value.heat_cooldown_rate && !std::isfinite(*value.heat_cooldown_rate)) {
                return QStringLiteral("heat_cooldown_rate 不是有限数值。");
            }
        } else if constexpr (std::is_same_v<T, domain::RobotDynamicData>) {
            if ((value.current_heat && !std::isfinite(*value.current_heat))
                || (value.last_projectile_fire_rate && !std::isfinite(*value.last_projectile_fire_rate))) {
                return QStringLiteral("机器人热量或射速不是有限数值。");
            }
        } else if constexpr (std::is_same_v<T, domain::RobotPosition>) {
            if (!value.hasFiniteValues()) return QStringLiteral("RobotPosition 坐标和朝向须为有限数值。");
        } else if constexpr (std::is_same_v<T, domain::RuneStatusSync>) {
            // The wire has no small/large discriminator. Leave applicability
            // to the reader. Do not silently change an unusual report to zero.
            if (value.average_rings && !std::isfinite(*value.average_rings))
                return QStringLiteral("RuneStatusSync.average_rings 必须为有限数值。");
        } else if constexpr (std::is_same_v<T, domain::RobotModuleData>) {
            for (const auto field : {value.power_manager, value.rfid, value.light_strip,
                    value.small_shooter, value.big_shooter, value.uwb, value.armor,
                    value.video_transmission, value.capacitor, value.main_controller}) {
                if (field && *field > 2)
                    return QStringLiteral("模块状态必须为 0、1 或 2。");
            }
            if (value.modular_42mm && *value.modular_42mm > 1)
                return QStringLiteral("42mm 安装权限必须为 0 或 1。");
        }
        return {};
    }, message);
}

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
            {Wire::kCurrentHealthFieldNumber, Wire::kLastProjectileFireRateFieldNumber});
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
    const auto error = validate(result);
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
        downlink<GlobalUnitStatus>(1, {FieldCheck::BeforeParse,
            GlobalUnitStatus::kBaseHealthFieldNumber, GlobalUnitStatus::kRobotBulletsFieldNumber}),
        downlink<GlobalLogisticsStatus>(1, {FieldCheck::AfterParse,
            GlobalLogisticsStatus::kRemainingEconomyFieldNumber, GlobalLogisticsStatus::kEncryptionLevelFieldNumber}),
        downlink<RobotStaticStatus>(1, {FieldCheck::AfterParse,
            RobotStaticStatus::kConnectionStateFieldNumber, RobotStaticStatus::kMaxChassisEnergyFieldNumber}),
        downlink<RobotDynamicStatus>(10, {FieldCheck::AfterParse,
            RobotDynamicStatus::kCurrentBufferEnergyFieldNumber, RobotDynamicStatus::kCanRemoteAmmoFieldNumber}),
        downlink<RobotModuleStatus>(1),
        downlink<RobotInjuryStat>(1),
        downlink<RobotRespawnStatus>(1),
        downlink<GlobalSpecialMechanism>(1),
        downlink<Event>(0),
        downlink<RobotPosition>(1, {FieldCheck::BeforeParse,
            RobotPosition::kXFieldNumber, RobotPosition::kRobotIdFieldNumber}),
        // 增益获得时立即触发，持续期间按 1 Hz 更新。
        downlink<Buff>(1, {FieldCheck::BeforeParse,
            Buff::kRobotIdFieldNumber, Buff::kBuffLeftTimeFieldNumber}),
        downlink<PenaltyInfo>(0, {FieldCheck::BeforeParse,
            PenaltyInfo::kPenaltyTypeFieldNumber, PenaltyInfo::kTotalPenaltyNumFieldNumber}),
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
        return {std::nullopt, QStringLiteral("本批尚不支持该 topic：%1").arg(topic)};
    }
    if (payload.size() > detail::maxLocalPayloadBytes) {
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    }
    return entry->parse(payload, entry->fields);
}

EncodeResult encode(const domain::BasicMessage &message)
{
    const auto error = validate(message);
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
