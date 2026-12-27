#pragma once

#include "BasicCodec.h"
#include "domain/RemoteHeal.h"

#include <cstdint>
#include <optional>

namespace rm27::protocol {

// §2.2.25 仅上行。10 Hz 为整个主题的上限，各种请求共用一个发送间隔。
inline constexpr TopicContract commonCommandContract{"CommonCommand", 10, 1};
inline constexpr int commonCommandMinimumIntervalMs = 1000 / commonCommandContract.frequencyHz;

enum class CommonCommandType : std::int64_t {
    Exchange17mm = 1,
    Exchange42mm = 2,
    ConfirmRespawn = 3,
    ImmediateRespawn = 4,
    RemoteAmmo = 5,
    RemoteHeal = 6
};

struct CommonCommandData {
    std::uint32_t cmd_type;
    // 仅两种复活命令可省略零参数。保留字段是否出现，便于核对线上字节。
    std::optional<std::uint32_t> param;
};

struct CommonCommandDecodeResult {
    std::optional<CommonCommandData> message;
    QString error;
};

// 同步编解码，结果按值返回，失败时 error 非空。先校验有符号输入，再转换为 uint32。
// 只检查 P-006 的参数约定，费用、资格、限频与发送由调用方处理。
EncodeResult encodeCommonCommand(std::int64_t cmdType, std::int64_t param);
CommonCommandDecodeResult decodeCommonCommand(const QByteArray &payload);

// 普通兑换传实际发数。远程补弹按口径传约定发数，回血传整数百分比。
EncodeResult encodeExchange17mm(std::int64_t rounds);
EncodeResult encodeExchange42mm(std::int64_t rounds);
EncodeResult encodeConfirmRespawn();
EncodeResult encodeImmediateRespawn();
EncodeResult encodeRemoteAmmo17mm();
EncodeResult encodeRemoteAmmo42mm();
EncodeResult encodeRemoteHeal(std::int64_t percent = domain::RemoteHeal::nominalPercent);

} // namespace rm27::protocol
