#pragma once

#include <optional>
#include <string_view>

namespace rm27::domain {

enum class RunMode { Official, Simulation, Preview };

// 只接受配置中的小写原值，识别失败返回空，禁止自动回退到预览。
std::optional<RunMode> parseRunMode(std::string_view value);

} // namespace rm27::domain

