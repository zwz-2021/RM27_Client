#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.29 上行只携带本次请求的字段。省略确认与显式 false 的编码不同，断线后不得重放确认。
struct DartCommand {
    std::optional<std::uint32_t> target_id;
    std::optional<bool> open; // 请求开关，区别于同步报文的三态编号
    std::optional<bool> launch_confirm;
};

} // namespace rm27::domain
