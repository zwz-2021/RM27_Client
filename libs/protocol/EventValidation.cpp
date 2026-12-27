#include "EventValidation.h"

#include "WireValidation.h"
#include "rm27_base.pb.h"

#include <QJsonDocument>
#include <QJsonObject>
#include <google/protobuf/unknown_field_set.h>

#include <cstddef>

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
            : QStringLiteral("飞镖命中事件 param 应为命中方（1 或 2）,命中目标（1 至 5），用英文逗号分隔");
    case EventKind::OpponentDartGateOpened:
        return value.isOpponentDartGateOpened() ? QString{}
            : QStringLiteral("对方飞镖闸门开启事件应无参数");
    case EventKind::OwnBaseAttacked:
        return value.isOwnBaseAttacked() ? QString{}
            : QStringLiteral("己方基地遭到攻击事件应无参数");
    case EventKind::OpponentOutpostStop:
        return value.isOpponentOutpostStop() ? QString{}
            : QStringLiteral("对方前哨站停转事件应无参数");
    case EventKind::OpponentBaseArmorOpen:
        return value.isOpponentBaseArmorOpen() ? QString{}
            : QStringLiteral("对方基地护甲展开事件应无参数");
    case EventKind::HeavyBufferEntry:
        return value.isHeavyBufferEntry() ? QString{}
            : QStringLiteral("重装进入强制退出缓冲期事件未定义非空参数");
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

} // namespace

QString checkEventFields(const wire::Event &event, const QByteArray &payload)
{
    // §2.2.7 所有编号共用同一对字段。错类型会被生成解析器当作扩展字段保留，
    // 不能把它当成省略参数。真正的扩展编号仍可跳过。
    const auto &unknown = event.GetReflection()->GetUnknownFields(event);
    for (int i = 0; i < unknown.field_count(); ++i) {
        const int field = unknown.field(i).number();
        if (field == wire::Event::kEventIdFieldNumber) {
            return QStringLiteral("事件 event_id 类型错误，应为整数。");
        }
        if (field == wire::Event::kParamFieldNumber) {
            return QStringLiteral("事件 param 类型错误，应为字符串。");
        }
    }

    // 每个原始编号都必须能表示为 int32。截窄后可能与已定义事件同号。
    constexpr auto idField = wire::Event::kEventIdFieldNumber;
    return validateWireFields(payload, *wire::Event::descriptor(), idField, idField);
}

QString validateEvent(const domain::EventData &value)
{
    const auto reason = eventIssue(value);
    return reason.isEmpty() ? QString{} : reason + QStringLiteral("，收到 ") + receivedFields(value);
}

} // namespace rm27::protocol::detail
