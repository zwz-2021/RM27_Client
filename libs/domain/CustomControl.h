#pragma once

namespace rm27::domain {

// 通信 §2.2.2 限制 data 本身的字节数，不计入 Protobuf 字段头和长度。
inline constexpr int customControlMaxDataBytes = 60;

} // namespace rm27::domain
