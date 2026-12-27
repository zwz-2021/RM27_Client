#pragma once

#include "domain/AssemblyCommand.h"
#include "domain/BasicData.h"
#include "domain/CustomControl.h"
#include "domain/DartCommand.h"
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

// §2.2.2. Offline wire contract only. Absence is distinct from an explicit empty block.
inline constexpr TopicContract customControlContract{"CustomControl", 75, 1};
inline constexpr qsizetype customControlMaxDataBytes = domain::customControlMaxDataBytes;

struct CustomControlDecodeResult {
    std::optional<QByteArray> data;
    QString error;
};

EncodeResult encodeCustomControl(const std::optional<QByteArray> &data);
CustomControlDecodeResult decodeCustomControl(const QByteArray &payload);

// §2.2.18. Offline wire layout only. Seat policy and click intervals are separate.
inline constexpr TopicContract mapClickCmdContract{"MapClickCmd", 0, 1};

struct MapClickCmdDecodeResult {
    std::optional<domain::MapClickCmd> command;
    QString error;
};

EncodeResult encodeMapClickCmd(const domain::MapClickCmd &command);
MapClickCmdDecodeResult decodeMapClickCmd(const QByteArray &payload);

// Triggered uplink, 10 Hz maximum. Kept out of the downlink contract table.
inline constexpr TopicContract runeActivateCommandContract{"RuneActivateCommand", 10, 1};

struct RuneActivateDecodeResult {
    std::optional<std::uint32_t> activate; // Raw field, including explicit zero and unknown codes.
    QString error; // Empty on a valid payload, even when the field is absent.
};

// Offline only. There is just one defined request and no implied permission or outcome.
EncodeResult encodeRuneActivateCommand();
RuneActivateDecodeResult decodeRuneActivateCommand(const QByteArray &payload);

// §2.2.21. Triggered uplink, at most 10 Hz. No default operation or difficulty.
inline constexpr TopicContract assemblyCommandContract{"AssemblyCommand", 10, 1};

struct AssemblyCommandDecodeResult {
    std::optional<domain::AssemblyCommand> command;
    QString error;
};

EncodeResult encodeAssemblyCommand(const domain::AssemblyCommand &command);
AssemblyCommandDecodeResult decodeAssemblyCommand(const QString &topic, const QByteArray &payload);

// §2.2.23. Offline samples only. Keep raw codes and presence independent
// of seat permissions, valid selections and the separate 1 Hz downlink.
inline constexpr TopicContract performanceCommandContract{"RobotPerformanceSelectionCommand", 10, 1};

struct PerformanceCommandDecodeResult {
    std::optional<domain::RobotPerformanceSelectionCommand> command;
    QString error;
};

EncodeResult encodePerformanceCommand(const domain::RobotPerformanceSelectionCommand &command);
PerformanceCommandDecodeResult decodePerformanceCommand(const QByteArray &payload);

// §2.2.29. Offline samples only. The gate switch and launch confirmation
// are independent booleans. Neither is an observed gate state or a launch result.
inline constexpr TopicContract dartCommandContract{"DartCommand", 10, 1};

struct DartCommandDecodeResult {
    std::optional<domain::DartCommand> command;
    QString error;
};

EncodeResult encodeDartCommand(const domain::DartCommand &command);
DartCommandDecodeResult decodeDartCommand(const QByteArray &payload);

// §2.2.31. Only a defined operation can be constructed. A raw received
// code (including zero or an unknown number) does not authorize an action.
inline constexpr TopicContract sentryCtrlCommandContract{"SentryCtrlCommand", 10, 1};

struct SentryCtrlCommandDecodeResult {
    std::optional<std::uint32_t> command_id;
    QString error;
};

EncodeResult encodeSentryCtrlCommand(std::int64_t commandId);
// Prevent true or a fractional input from implicitly selecting an operation.
template<class T, std::enable_if_t<!std::is_integral_v<T> || std::is_same_v<T, bool>, int> = 0>
EncodeResult encodeSentryCtrlCommand(T) = delete;
SentryCtrlCommandDecodeResult decodeSentryCtrlCommand(const QByteArray &payload);

} // namespace rm27::protocol
