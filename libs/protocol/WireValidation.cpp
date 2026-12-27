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
    return {};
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

        const auto result = reader.readIntegers(*field);
        if (result == IntegerResult::BadPackedValue) {
            return QStringLiteral("%1 中的 %2 含无效整数。")
                .arg(QString::fromStdString(message.name()), QString::fromStdString(field->name()));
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
