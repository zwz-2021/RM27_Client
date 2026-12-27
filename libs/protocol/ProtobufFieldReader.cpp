#include "ProtobufFieldReader.h"

#include <google/protobuf/wire_format_lite.h>

#include <cmath>
#include <limits>

namespace rm27::protocol {
namespace {

using Field = google::protobuf::FieldDescriptor;
using Wire = google::protobuf::internal::WireFormatLite;
constexpr int MaxVarint32Bytes = 5;
constexpr int MaxVarint64Bytes = 10;

bool fitsInteger(std::uint64_t value, Field::Type type)
{
    switch (type) {
    case Field::TYPE_UINT32:
        return value <= std::numeric_limits<std::uint32_t>::max();
    case Field::TYPE_UINT64:
        return true;
    case Field::TYPE_INT32:
        // 负 int32 在线上按符号位扩展到 64 位。
        return value <= std::numeric_limits<std::int32_t>::max()
            || value >= static_cast<std::uint64_t>(std::numeric_limits<std::int32_t>::min());
    case Field::TYPE_BOOL:
        return value <= 1;
    default:
        return false;
    }
}

} // namespace

ProtobufFieldReader::ProtobufFieldReader(QByteArrayView payload)
    : payload_(payload),
      input_(reinterpret_cast<const std::uint8_t *>(payload.constData()), static_cast<int>(payload.size()))
{
}

bool ProtobufFieldReader::atEnd() const
{
    return input_.CurrentPosition() == payload_.size();
}

bool ProtobufFieldReader::insideGroup() const
{
    return !groups_.empty();
}

bool ProtobufFieldReader::nextField(int &fieldNumber)
{
    const int start = input_.CurrentPosition();
    std::uint64_t rawTag = 0;
    if (!input_.ReadVarint64(&rawTag) || rawTag > std::numeric_limits<std::uint32_t>::max()
        || input_.CurrentPosition() - start > MaxVarint32Bytes) {
        return false;
    }
    tag_ = static_cast<std::uint32_t>(rawTag);
    fieldNumber = Wire::GetTagFieldNumber(tag_);
    return fieldNumber != 0;
}

bool ProtobufFieldReader::readLength(int &lengthBytes)
{
    const int start = input_.CurrentPosition();
    return input_.ReadVarintSizeAsInt(&lengthBytes)
        && input_.CurrentPosition() - start <= MaxVarint32Bytes
        && lengthBytes <= input_.BytesUntilLimit();
}

bool ProtobufFieldReader::readInteger(Field::Type type)
{
    const int start = input_.CurrentPosition();
    std::uint64_t value = 0;
    if (!input_.ReadVarint64(&value) || !fitsInteger(value, type)) {
        return false;
    }
    // 第十字节只剩一个有效位，生成解析器可能忽略其余高位。
    const int end = input_.CurrentPosition();
    return end - start < MaxVarint64Bytes || static_cast<unsigned char>(payload_.at(end - 1)) <= 1;
}

bool ProtobufFieldReader::skipUnknown()
{
    // 未知的定长段只检查边界。旧式 group 仍要按层匹配首尾字段号。
    const int field = Wire::GetTagFieldNumber(tag_);
    switch (Wire::GetTagWireType(tag_)) {
    case Wire::WIRETYPE_VARINT:
        return readInteger(Field::TYPE_UINT64);
    case Wire::WIRETYPE_LENGTH_DELIMITED:
        return readBytes().has_value();
    case Wire::WIRETYPE_START_GROUP:
        if (!input_.IncrementRecursionDepth()) {
            return false;
        }
        groups_.push_back(field);
        return true;
    case Wire::WIRETYPE_END_GROUP:
        if (groups_.empty() || groups_.back() != field) {
            return false;
        }
        groups_.pop_back();
        input_.DecrementRecursionDepth();
        return true;
    default:
        return Wire::SkipField(&input_, tag_);
    }
}

bool ProtobufFieldReader::isLengthDelimited() const
{
    return Wire::GetTagWireType(tag_) == Wire::WIRETYPE_LENGTH_DELIMITED;
}

std::optional<QByteArrayView> ProtobufFieldReader::readBytes()
{
    int lengthBytes = 0;
    if (!isLengthDelimited() || !readLength(lengthBytes)) {
        return std::nullopt;
    }
    const auto bytes = payload_.sliced(input_.CurrentPosition(), lengthBytes);
    if (!input_.Skip(lengthBytes)) {
        return std::nullopt;
    }
    return bytes;
}

bool ProtobufFieldReader::readFiniteFloat()
{
    std::uint32_t bits = 0;
    return Wire::GetTagWireType(tag_) == Wire::WIRETYPE_FIXED32
        && input_.ReadLittleEndian32(&bits) && std::isfinite(Wire::DecodeFloat(bits));
}

ProtobufFieldReader::IntegerResult ProtobufFieldReader::readIntegers(const Field &field, int *remaining)
{
    const auto readOne = [&] {
        if (remaining && --*remaining < 0) {
            return IntegerResult::TooMany;
        }
        return readInteger(field.type()) ? IntegerResult::Valid : IntegerResult::BadValue;
    };
    if (Wire::GetTagWireType(tag_) == Wire::WIRETYPE_VARINT) {
        return readOne();
    }
    if (!field.is_repeated() || !isLengthDelimited()) {
        return IntegerResult::BadValue;
    }

    // 同一数组可以分段并夹杂单项。各段单独限长，不能从下一段借字节。
    int lengthBytes = 0;
    if (!readLength(lengthBytes)) {
        return IntegerResult::BadLength;
    }
    const auto previous = input_.PushLimit(lengthBytes);
    auto result = IntegerResult::Valid;
    while (result == IntegerResult::Valid && input_.BytesUntilLimit() > 0) {
        result = readOne();
    }
    input_.PopLimit(previous);
    return result == IntegerResult::BadValue ? IntegerResult::BadPackedValue : result;
}

} // namespace rm27::protocol
