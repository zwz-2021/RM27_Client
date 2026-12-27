#pragma once

#include "BasicCodec.h"
#include "WireValidation.h"

#include <string>

namespace rm27::protocol::detail {

// 各上行共用接收边界。先逐次检查原始字段，避免同号的后值覆盖错误。
template<class Request>
QString parseRequest(const QByteArray &payload, Request &request, int firstField, int lastField)
{
    if (payload.size() > maxLocalPayloadBytes) {
        return QStringLiteral("负载超过本地 1 MiB 防护上限。");
    }
    const auto &descriptor = *Request::descriptor();
    const auto error = validateWireFields(payload, descriptor, firstField, lastField);
    if (!error.isEmpty()) {
        return error;
    }
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size()))) {
        return QStringLiteral("%1 Protobuf 负载不完整或格式错误。").arg(QString::fromStdString(descriptor.name()));
    }
    return {};
}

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
