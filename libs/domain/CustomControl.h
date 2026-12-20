#pragma once

namespace rm27::domain {

// Communication §2.2.2 limits the contents of data, excluding Protobuf framing.
inline constexpr int customControlMaxDataBytes = 60;

} // namespace rm27::domain
