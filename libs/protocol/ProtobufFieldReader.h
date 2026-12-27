#pragma once

#include <QByteArrayView>
#include <google/protobuf/descriptor.h>
#include <google/protobuf/io/coded_stream.h>

#include <cstdint>
#include <optional>
#include <vector>

namespace rm27::protocol {

// 解码前逐个核对字段，防止生成代码的窄化或后写覆盖掩盖坏值。
// 单次同步扫描，payload 由调用方持有且须已通过本地大小检查。
// 每次 nextField 成功后只读取或跳过一次，任一步失败就放弃整包。
class ProtobufFieldReader {
public:
    enum class IntegerResult { Valid, BadLength, BadValue, BadPackedValue, TooMany };

    explicit ProtobufFieldReader(QByteArrayView payload);

    bool atEnd() const;
    bool insideGroup() const;
    bool nextField(int &fieldNumber);
    bool skipUnknown();

    bool isLengthDelimited() const;
    // 返回原载荷的借用视图，空段合法。长度错误或截断返回空 optional。
    std::optional<QByteArrayView> readBytes();
    bool readFiniteFloat();
    // remaining 为该字段在整包内的剩余项数，空指针表示不在此处限制项数。
    IntegerResult readIntegers(const google::protobuf::FieldDescriptor &field, int *remaining = nullptr);

private:
    bool readLength(int &lengthBytes);
    bool readInteger(google::protobuf::FieldDescriptor::Type type);

    QByteArrayView payload_;
    google::protobuf::io::CodedInputStream input_;
    std::uint32_t tag_ = 0;
    std::vector<int> groups_;
};

} // namespace rm27::protocol
