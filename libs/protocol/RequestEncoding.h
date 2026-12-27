#pragma once

#include "BasicCodec.h"

#include <string>

namespace rm27::protocol::detail {

// 只负责命令与载荷转换。空载荷可能表示所有字段缺失，用 error 判断失败。
template<class Request>
EncodeResult serializeRequest(const Request &request, const TopicContract &contract)
{
    const auto topic = QString::fromLatin1(contract.name);
    std::string bytes;
    if (!request.SerializeToString(&bytes)) {
        return {{}, {}, QStringLiteral("%1 Protobuf 编码失败。").arg(topic)};
    }
    return {topic, QByteArray::fromStdString(bytes), {}};
}

} // namespace rm27::protocol::detail
