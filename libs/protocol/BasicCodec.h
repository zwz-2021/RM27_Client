#pragma once

#include "domain/AssemblyCommand.h"
#include "domain/BasicData.h"
#include "domain/CustomControl.h"
#include "domain/DartCommand.h"
#include "domain/KeyboardMouseControl.h"
#include "domain/MapClickCmd.h"
#include "domain/PerformanceSelectionCommand.h"

#include <QByteArray>
#include <QString>
#include <cstdint>
#include <optional>
#include <type_traits>

namespace rm27::protocol {

struct TopicContract {
    const char *name;
    int frequencyHz; // 周期频率或上行频率上限。0 表示没有周期时限的触发事件。
    int maximumQos;
};

// 只查询下行主题，精确区分大小写。未知返回空指针，成功结果由静态主题表持有。
const TopicContract *contractFor(const QString &topic);

// 只查通信表 2-1 的终端上行主题。静态常量由协议库持有，未知及下行主题返回空指针。
// 返回值用于查方向、频率与 QoS 上限，操作许可由会话独立判断。
const TopicContract *uplinkContractFor(const QString &topic);

struct DecodeResult {
    std::optional<domain::BasicMessage> message;
    QString error;
};

struct EncodeResult {
    QString topic;
    QByteArray payload;
    QString error;
};

// 同步完成下行消息与字节的转换。结果按值返回，error 非空时不交付部分数据。
// 可选字段的缺失与显式零分别保留，解码不合并旧状态。
DecodeResult decode(const QString &topic, const QByteArray &payload);
EncodeResult encode(const domain::BasicMessage &message);

// 上行接口只做同步编解码，调用方负责鉴权、限频与发布。失败由返回值的 error 说明。
// §2.2.1 发送只使用低 16 位。解码保留完整 uint32 供诊断，不占用官方键鼠来源。
inline constexpr TopicContract keyboardMouseContract{"KeyboardMouseControl", 75, 1};

struct KeyboardMouseDecodeResult {
    std::optional<domain::KeyboardMouseControl> control;
    QString error;
};

EncodeResult encodeKeyboardMouseControl(const domain::KeyboardMouseControl &control);
KeyboardMouseDecodeResult decodeKeyboardMouseControl(const QByteArray &payload);

// §2.2.2 缺失与显式空块分开保留。长度上限按 data 字节数计算。
inline constexpr TopicContract customControlContract{"CustomControl", 75, 1};
inline constexpr qsizetype customControlMaxDataBytes = domain::customControlMaxDataBytes;

struct CustomControlDecodeResult {
    std::optional<QByteArray> data;
    QString error;
};

EncodeResult encodeCustomControl(const std::optional<QByteArray> &data);
CustomControlDecodeResult decodeCustomControl(const QByteArray &payload);

// §2.2.18 地图点击的席位与间隔限制由应用层判断，坐标单位为米。
inline constexpr TopicContract mapClickCmdContract{"MapClickCmd", 0, 1};

struct MapClickCmdDecodeResult {
    std::optional<domain::MapClickCmd> command;
    QString error;
};

EncodeResult encodeMapClickCmd(const domain::MapClickCmd &command);
MapClickCmdDecodeResult decodeMapClickCmd(const QByteArray &payload);

// 触发上行，最高 10 Hz。下行状态另行接收。
inline constexpr TopicContract runeActivateCommandContract{"RuneActivateCommand", 10, 1};

struct RuneActivateDecodeResult {
    std::optional<std::uint32_t> activate; // 保留显式零与未知编号。
    QString error; // 缺字段的合法报文也返回空错误。
};

// 只构造已定义的开启请求，不能据此判定生效。
EncodeResult encodeRuneActivateCommand();
RuneActivateDecodeResult decodeRuneActivateCommand(const QByteArray &payload);

// §2.2.21 最高 10 Hz。解码同时核对主题，不补操作和难度默认值。
inline constexpr TopicContract assemblyCommandContract{"AssemblyCommand", 10, 1};

struct AssemblyCommandDecodeResult {
    std::optional<domain::AssemblyCommand> command;
    QString error;
};

EncodeResult encodeAssemblyCommand(const domain::AssemblyCommand &command);
AssemblyCommandDecodeResult decodeAssemblyCommand(const QString &topic, const QByteArray &payload);

// §2.2.23 保留原始编号与存在性。选项是否合法由业务规则判断，实际选择按 1 Hz 下行确认。
inline constexpr TopicContract performanceCommandContract{"RobotPerformanceSelectionCommand", 10, 1};

struct PerformanceCommandDecodeResult {
    std::optional<domain::RobotPerformanceSelectionCommand> command;
    QString error;
};

EncodeResult encodePerformanceCommand(const domain::RobotPerformanceSelectionCommand &command);
PerformanceCommandDecodeResult decodePerformanceCommand(const QByteArray &payload);

// §2.2.29 闸门开关与发射确认是独立的布尔请求，均不代表实际状态。
inline constexpr TopicContract dartCommandContract{"DartCommand", 10, 1};

struct DartCommandDecodeResult {
    std::optional<domain::DartCommand> command;
    QString error;
};

EncodeResult encodeDartCommand(const domain::DartCommand &command);
DartCommandDecodeResult decodeDartCommand(const QByteArray &payload);

// §2.2.31 仅允许构造已定义的干预指令。解码保留未知原值，不授予权限。
inline constexpr TopicContract sentryCtrlCommandContract{"SentryCtrlCommand", 10, 1};

struct SentryCtrlCommandDecodeResult {
    std::optional<std::uint32_t> command_id;
    QString error;
};

EncodeResult encodeSentryCtrlCommand(std::int64_t commandId);
// 防止布尔值或小数隐式选中操作。
template<class T, std::enable_if_t<!std::is_integral_v<T> || std::is_same_v<T, bool>, int> = 0>
EncodeResult encodeSentryCtrlCommand(T) = delete;
SentryCtrlCommandDecodeResult decodeSentryCtrlCommand(const QByteArray &payload);

} // namespace rm27::protocol
