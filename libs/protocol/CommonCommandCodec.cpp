#include "CommonCommandCodec.h"

#include "RequestEncoding.h"
#include "WireValidation.h"
#include "domain/Ammunition.h"
#include "rm27_base.pb.h"

#include <limits>

namespace rm27::protocol {
namespace {

using Command = CommonCommandType;
using domain::RemoteAmmo;

bool isRespawn(Command command)
{
    return command == Command::ConfirmRespawn || command == Command::ImmediateRespawn;
}

QString validateParameter(Command command, std::int64_t param)
{
    if (command < Command::Exchange17mm || command > Command::RemoteHeal) {
        return QStringLiteral("CommonCommand.cmd_type 必须为 1 至 6。");
    }
    if (param < 0 || param > std::numeric_limits<std::uint32_t>::max()) {
        return QStringLiteral("CommonCommand.param 必须在 uint32 范围内。");
    }

    const auto value = static_cast<std::uint32_t>(param);
    switch (command) {
    case Command::Exchange17mm:
    case Command::Exchange42mm: {
        // 这里仅验发数步长。全队累计上限不能用单条报文判断。
        const auto &exchange = command == Command::Exchange17mm ? domain::ordinary17mm : domain::ordinary42mm;
        if (!exchange.matchesStep(value)) {
            return command == Command::Exchange17mm
                ? QStringLiteral("17mm 普通兑换发数必须为正数且为 %1 的倍数。").arg(exchange.unit)
                : QStringLiteral("42mm 普通兑换发数必须为正数。");
        }
        break;
    }
    case Command::ConfirmRespawn:
    case Command::ImmediateRespawn:
        if (value != 0) {
            return QStringLiteral("复活参数按 P-006 沿用 RM26 客户端的 0，不填写机器人 ID 或索引。");
        }
        break;
    case Command::RemoteAmmo:
        // P-006 仅沿用 RM26 面板确认的两种构造值，不能据此断定官方拒绝其他数量。
        if (value != RemoteAmmo::smallRounds && value != RemoteAmmo::largeRounds) {
            return QStringLiteral("本次远程补弹沿用 RM26 的 17mm %1 发或 42mm %2 发。")
                .arg(RemoteAmmo::smallRounds).arg(RemoteAmmo::largeRounds);
        }
        break;
    case Command::RemoteHeal:
        if (value == 0 || value > 100) {
            return QStringLiteral("远程回血参数为 1 至 100 的整数百分比，RM26 面板默认 %1。")
                .arg(domain::RemoteHeal::nominalPercent);
        }
        break;
    }
    return {};
}

EncodeResult encodeRequest(Command command, std::int64_t param)
{
    const auto error = validateParameter(command, param);
    if (!error.isEmpty()) {
        return {{}, {}, error};
    }
    wire::CommonCommand request;
    request.set_cmd_type(static_cast<std::uint32_t>(command));
    // 兼容 RM26 普通 proto3 标量的线上表示。复活发 08 03 或 08 04，不附带显式零。
    if (!isRespawn(command)) {
        request.set_param(static_cast<std::uint32_t>(param));
    }
    return detail::serializeRequest(request, commonCommandContract);
}

} // namespace

EncodeResult encodeCommonCommand(std::int64_t cmdType, std::int64_t param)
{
    return encodeRequest(static_cast<Command>(cmdType), param);
}

CommonCommandDecodeResult decodeCommonCommand(const QByteArray &payload)
{
    if (payload.size() > detail::maxLocalPayloadBytes) {
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    }
    wire::CommonCommand request;
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size()))) {
        return {std::nullopt, QStringLiteral("CommonCommand Protobuf 负载不完整或格式错误。")};
    }
    if (!request.has_cmd_type()) {
        return {std::nullopt, QStringLiteral("CommonCommand 缺少 cmd_type。")};
    }
    const auto command = static_cast<Command>(request.cmd_type());
    if (!request.has_param() && !isRespawn(command)) {
        return {std::nullopt, QStringLiteral("该 CommonCommand 缺少 param。")};
    }
    const auto error = validateParameter(command, request.param());
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    CommonCommandData result{request.cmd_type(), std::nullopt};
    if (request.has_param()) {
        result.param = request.param();
    }
    return {result, {}};
}

EncodeResult encodeExchange17mm(std::int64_t rounds)
{
    return encodeRequest(Command::Exchange17mm, rounds);
}

EncodeResult encodeExchange42mm(std::int64_t rounds)
{
    return encodeRequest(Command::Exchange42mm, rounds);
}

EncodeResult encodeConfirmRespawn()
{
    return encodeRequest(Command::ConfirmRespawn, 0);
}

EncodeResult encodeImmediateRespawn()
{
    return encodeRequest(Command::ImmediateRespawn, 0);
}

EncodeResult encodeRemoteAmmo17mm()
{
    return encodeRequest(Command::RemoteAmmo, RemoteAmmo::smallRounds);
}

EncodeResult encodeRemoteAmmo42mm()
{
    return encodeRequest(Command::RemoteAmmo, RemoteAmmo::largeRounds);
}

EncodeResult encodeRemoteHeal(std::int64_t percent)
{
    return encodeRequest(Command::RemoteHeal, percent);
}

} // namespace rm27::protocol
