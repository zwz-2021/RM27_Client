#pragma once

#include <QByteArrayView>
#include <QString>

#include <initializer_list>

namespace google::protobuf {
class Descriptor;
}

namespace rm27::protocol::detail {

// 本地内存保护，独立于协议为各个字段规定的字节上限。
inline constexpr qsizetype maxLocalPayloadBytes = 1024 * 1024;

// 逐个检查 [firstField, lastField] 及 extras 中已定义的字段。同步借用载荷，成功返回空串。
QString validateWireFields(QByteArrayView payload, const google::protobuf::Descriptor &message,
                           int firstField, int lastField, std::initializer_list<int> extras = {});

QString mapClickCmdLengthError();
QString customControlLengthError();
QString byteBlockSizeError();
QString recipientSizeError();
QString radarCountError();

} // namespace rm27::protocol::detail
