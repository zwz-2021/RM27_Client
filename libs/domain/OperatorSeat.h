#pragma once

namespace rm27::domain {

// Locally configured operator seat, independent of the MQTT robot identity.
enum class OperatorSeat { Unspecified, Infantry, Heavy, Commander };

} // namespace rm27::domain
