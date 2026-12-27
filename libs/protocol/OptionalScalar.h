#pragma once

#include <optional>
#include <type_traits>

namespace rm27::protocol::detail {

// Protobuf 读取缺失的标量也会返回默认值。只用 has_* 判断是否提供，零和 false 均有效。
template<class Scalar>
std::optional<Scalar> readScalar(bool present, Scalar value)
{
    static_assert(std::is_arithmetic_v<Scalar>);
    return present ? std::optional<Scalar>(value) : std::nullopt;
}

} // namespace rm27::protocol::detail
