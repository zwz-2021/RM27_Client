#include "EventValidation.h"

#include "WireValidation.h"
#include "rm27_base.pb.h"

#include <QJsonDocument>
#include <QJsonObject>
#include <google/protobuf/unknown_field_set.h>

#include <algorithm>
#include <iterator>

namespace rm27::protocol::detail {
namespace {

using domain::EventKind;

QString eventIssue(const domain::EventData &value)
{
    if (!value.event_id) {
        return QStringLiteral("缺少事件编号 event_id");
    }
    const auto kind = value.kind();
    if (!kind) {
        // 未接入的编号仍需进入会话诊断，保留参数原文。
        return {};
    }

    switch (*kind) {
    case EventKind::Elimination:
        return value.elimination() ? QString{}
            : QStringLiteral("淘汰事件参数应依次提供被淘汰方和淘汰方的两个机器人编号，用英文逗号分隔");
    case EventKind::OutpostDestroyed:
        if (!value.param) {
            return QStringLiteral("前哨站被摧毁事件缺少 param");
        }
        return value.destroyedOutpostTeam() ? QString{}
            : QStringLiteral("前哨站被摧毁事件 param 应为字符串 11 或 111");
    case EventKind::LargeRuneResult:
        return value.largeRuneResult() ? QString{}
            : QStringLiteral("大能量机关成功激活结果 param 应为灯臂数（5–10 的整数）,平均环数（1–10 的数值）");
    case EventKind::RuneActivated:
        if (!value.param) {
            return QStringLiteral("能量机关激活事件缺少 param");
        }
        return value.activatedRune() ? QString{}
            : QStringLiteral("能量机关激活事件 param 应为字符串 1 或 2");
    case EventKind::RedOutpostControl:
    case EventKind::BlueOutpostControl:
        if (!value.param) {
            return QStringLiteral("前哨阵地事件缺少 param");
        }
        return value.positionControl() ? QString{}
            : QStringLiteral("前哨阵地事件 param 应为字符串 1、2、3 或 4");
    case EventKind::RedBaseControl:
    case EventKind::BlueBaseControl:
        if (!value.param) {
            return QStringLiteral("基地阵地事件缺少 param");
        }
        return value.positionControl() ? QString{}
            : QStringLiteral("基地阵地事件 param 应为字符串 1 或 2");
    case EventKind::DartHit:
        return value.dartHit() ? QString{}
            : QStringLiteral("飞镖命中须按命中方（1 或 2）、目标（1 至 5）用英文逗号分隔");
    case EventKind::OpponentDartGateOpened:
        return value.isOpponentDartGateOpened() ? QString{}
            : QStringLiteral("对方飞镖开闸不应携带参数");
    case EventKind::OwnBaseAttacked:
        return value.isOwnBaseAttacked() ? QString{}
            : QStringLiteral("基地受击通知不应携带参数");
    case EventKind::OpponentOutpostStop:
        return value.isOpponentOutpostStop() ? QString{}
            : QStringLiteral("对方前哨站停转事件应无参数");
    case EventKind::OpponentBaseArmorOpen:
        return value.isOpponentBaseArmorOpen() ? QString{}
            : QStringLiteral("对方基地护甲展开事件应无参数");
    case EventKind::HeavyBufferEntry:
        return value.isHeavyBufferEntry() ? QString{}
            : QStringLiteral("重装进入强制退出缓冲期事件未定义非空参数，本轮不解释该值");
    case EventKind::AssemblyResult:
        if (!value.param) {
            return QStringLiteral("装配结果事件缺少 param");
        }
        return value.assemblyResult() ? QString{}
            : QStringLiteral("装配结果事件 param 应为字符串 0 至 8 中的一个数字");
    case EventKind::ModularLauncherInstalled:
        return value.isModularLauncherInstalled() ? QString{}
            : QStringLiteral("重装安装 42 mm 模块事件未定义非空参数");
    }
    return {};
}

QString receivedFields(const domain::EventData &value)
{
    // 用 JSON 引号保留空串和换行的区别，预览在完整 UTF-8 字符边界截断。
    QJsonObject fields;
    if (value.event_id) {
        fields.insert(QStringLiteral("event_id"), *value.event_id);
    }
    if (value.param) {
        const auto &param = *value.param;
        constexpr std::size_t previewBytes = 96;
        if (param.size() <= previewBytes) {
            fields.insert(QStringLiteral("param"), QString::fromStdString(param));
        } else {
            auto lengthBytes = previewBytes;
            while (lengthBytes && (static_cast<unsigned char>(param[lengthBytes]) & 0xc0u) == 0x80u) {
                --lengthBytes;
            }
            fields.insert(QStringLiteral("param（已截断）"),
                          QString::fromUtf8(param.data(), static_cast<qsizetype>(lengthBytes)));
            fields.insert(QStringLiteral("原参数字节数"), static_cast<qint64>(param.size()));
        }
    }
    return QString::fromUtf8(QJsonDocument(fields).toJson(QJsonDocument::Compact));
}

// 生成解析器会把线型不符的已知字段放进未知字段集。
// 即使后面又出现合法值，也要保留原有事件诊断和逐次编号校验。
struct EventFieldRule {
    EventKind kind;
    const char *name;
    bool checkIdType;
    bool checkRawId;
    bool parameterRequired;
};

} // namespace

QString checkEventFields(const wire::Event &event, const QByteArray &payload)
{
    static constexpr EventFieldRule rules[] = {
        {EventKind::DartHit, "飞镖命中", false, true, true},
        {EventKind::OpponentDartGateOpened, "对方飞镖闸门开启", false, true, false},
        {EventKind::OpponentOutpostStop, "对方前哨站停转", false, false, false},
        {EventKind::OpponentBaseArmorOpen, "对方基地护甲展开", false, false, false},
        {EventKind::HeavyBufferEntry, "重装进入强制退出缓冲期", true, true, false},
        {EventKind::AssemblyResult, "装配结果", true, true, true},
        {EventKind::ModularLauncherInstalled, "重装安装 42 mm 模块", false, false, false},
    };
    const auto rule = std::find_if(std::begin(rules), std::end(rules), [&event](const EventFieldRule &item) {
        return static_cast<std::int32_t>(item.kind) == event.event_id();
    });
    if (rule == std::end(rules)) {
        return {};
    }
    const auto &unknown = event.GetReflection()->GetUnknownFields(event);
    for (int i = 0; i < unknown.field_count(); ++i) {
        const int field = unknown.field(i).number();
        if (field == wire::Event::kEventIdFieldNumber && rule->checkIdType) {
            return QStringLiteral("%1事件 event_id 类型错误，应为整数。").arg(QString::fromUtf8(rule->name));
        }
        if (field == wire::Event::kParamFieldNumber) {
            if (rule->kind == EventKind::DartHit || rule->kind == EventKind::OpponentDartGateOpened) {
                return QStringLiteral("飞镖通知 param 必须是字符串。");
            }
            const auto reason = rule->parameterRequired
                ? QStringLiteral("%1事件 param 类型错误，应为字符串。")
                : QStringLiteral("%1事件 param 类型错误，应为可省略的字符串。");
            return reason.arg(QString::fromUtf8(rule->name));
        }
    }
    if (!rule->checkRawId) {
        return {};
    }
    return detail::validateWireFields(payload, *wire::Event::descriptor(),
                              wire::Event::kEventIdFieldNumber, wire::Event::kEventIdFieldNumber);
}

QString validateEvent(const domain::EventData &value)
{
    const auto reason = eventIssue(value);
    return reason.isEmpty() ? QString{} : reason + QStringLiteral("，收到 ") + receivedFields(value);
}

} // namespace rm27::protocol::detail
