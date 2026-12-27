#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.21 上行请求。操作 0 是显式值，不能与缺失混淆。难度填报约定见 Q-046-01。
struct AssemblyCommand {
    std::optional<std::uint32_t> operation;
    std::optional<std::uint32_t> difficulty;
};

} // namespace rm27::domain
