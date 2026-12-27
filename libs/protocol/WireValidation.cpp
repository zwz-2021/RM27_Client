#include "WireValidation.h"

#include "BasicCodec.h"
#include "ProtobufFieldReader.h"
#include "rm27_base.pb.h"

#include <algorithm>

namespace rm27::protocol::detail {

QString mapClickCmdLengthError()
{
    return QStringLiteral("MapClickCmd.robot_id 必须为 %1 字节。").arg(domain::MapClickCmd::recipientBytes);
}

QString customControlLengthError()
{
    return QStringLiteral("CustomControl.data 不得超过 %1 字节。").arg(customControlMaxDataBytes);
}

QString byteBlockSizeError()
{
    return QStringLiteral("CustomByteBlock.data 不得超过 %1 字节。").arg(domain::CustomByteBlock::maxDataBytes);
}

QString recipientSizeError()
{
    return QStringLiteral("MapClickInfo.robot_id 必须为 %1 字节。").arg(domain::MapClickInfo::recipientBytes);
}

QString radarCountError()
{
    return QStringLiteral("RadarInfoToClient.robot_info 必须为 %1 项。").arg(domain::RadarInfoToClient::robotCount);
}

namespace {

QString checkByteLength(const google::protobuf::Descriptor &message, qsizetype sizeBytes)
{
    if (&message == wire::MapClickCmd::descriptor() && sizeBytes != domain::MapClickCmd::recipientBytes) {
        return mapClickCmdLengthError();
    }
    if (&message == wire::CustomControl::descriptor() && sizeBytes > customControlMaxDataBytes) {
        return customControlLengthError();
    }
    if (&message == wire::CustomByteBlock::descriptor() && sizeBytes > domain::CustomByteBlock::maxDataBytes) {
        return byteBlockSizeError();
    }
    if (&message == wire::MapClickInfo::descriptor() && sizeBytes != domain::MapClickInfo::recipientBytes) {
        return recipientSizeError();
    }
    return {};
}

QString checkRadarEntry(ProtobufFieldReader &reader, int ordinal)
{
    if (!reader.isLengthDelimited()) {
        return QStringLiteral("RadarInfoToClient.robot_info 应为雷达子消息。");
    }
    if (ordinal > domain::RadarInfoToClient::robotCount) {
        return radarCountError();
    }
    const auto robot = reader.readBytes();
    if (!robot) {
        return QStringLiteral("RadarInfoToClient 负载不完整或格式错误。");
    }
    // 子消息只借用当前槽位的字节，截断的整数不能跨到下一台机器人。
    using Robot = wire::RadarSingleRobotInfo;
    const auto error = validateWireFields(*robot, *Robot::descriptor(),
        Robot::kTargetPosXFieldNumber, Robot::kIsHighLightFieldNumber);
    return error.isEmpty() ? QString{} : QStringLiteral("RadarInfoToClient 第 %1 项：%2").arg(ordinal).arg(error);
}

} // namespace

QString validateWireFields(QByteArrayView payload, const google::protobuf::Descriptor &message,
                           int firstField, int lastField, std::initializer_list<int> extras)
{
    using Field = google::protobuf::FieldDescriptor;
    using IntegerResult = ProtobufFieldReader::IntegerResult;
    const auto malformed = [&message] {
        return QStringLiteral("%1 负载不完整或格式错误。").arg(QString::fromStdString(message.name()));
    };
    ProtobufFieldReader reader(payload);
    const bool pathPlan = &message == wire::RobotPathPlanInfo::descriptor();
    const bool radar = &message == wire::RadarInfoToClient::descriptor();
    int remainingX = domain::RobotPathPlanInfo::offsetCount;
    int remainingY = domain::RobotPathPlanInfo::offsetCount;
    int radarCount = 0;
    while (!reader.atEnd()) {
        int number = 0;
        if (!reader.nextField(number)) {
            return malformed();
        }
        const bool checked = (number >= firstField && number <= lastField)
            || std::find(extras.begin(), extras.end(), number) != extras.end();
        const auto *field = checked && !reader.insideGroup() ? message.FindFieldByNumber(number) : nullptr;
        if (!field) {
            if (!reader.skipUnknown()) {
                return malformed();
            }
            continue;
        }
        if (radar) {
            const auto error = checkRadarEntry(reader, ++radarCount);
            if (!error.isEmpty()) {
                return error;
            }
            continue;
        }
        if (field->type() == Field::TYPE_BYTES) {
            if (!reader.isLengthDelimited()) {
                return QStringLiteral("%1.%2 应为字节字段。")
                    .arg(QString::fromStdString(message.name()), QString::fromStdString(field->name()));
            }
            const auto bytes = reader.readBytes();
            if (!bytes) {
                return malformed();
            }
            const auto error = checkByteLength(message, bytes->size());
            if (!error.isEmpty()) {
                return error;
            }
            continue;
        }
        if (field->type() == Field::TYPE_FLOAT) {
            if (!reader.readFiniteFloat()) {
                return QStringLiteral("%1 第 %2 字段应为有限的 float。")
                    .arg(QString::fromStdString(message.name())).arg(number);
            }
            continue;
        }

        // 两轴分别累计，生成对象分配数组前即拒绝超长报文。
        int *remaining = nullptr;
        if (pathPlan && field->is_repeated()) {
            remaining = number == wire::RobotPathPlanInfo::kOffsetXFieldNumber ? &remainingX : &remainingY;
        }
        const auto result = reader.readIntegers(*field, remaining);
        if (result == IntegerResult::TooMany) {
            return QStringLiteral("RobotPathPlanInfo 的 %1 超过 %2 项。")
                .arg(QString::fromStdString(field->name())).arg(domain::RobotPathPlanInfo::offsetCount);
        }
        if (result == IntegerResult::BadLength) {
            return malformed();
        }
        if (result != IntegerResult::Valid) {
            return QStringLiteral("%1 第 %2 字段应为有效的 %3。")
                .arg(QString::fromStdString(message.name())).arg(number).arg(QString::fromLatin1(field->type_name()));
        }
    }
    return reader.insideGroup() ? malformed() : QString{};
}

} // namespace rm27::protocol::detail
