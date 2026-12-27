#pragma once

#include "BasicData.h"

namespace rm27::domain {

// §2.2.4 fixes the R and B sites. Control codes and the two base fields
// are relative to the receiver. Compare only values from the same report.
struct BaseDefense {
    Team site;
    bool allied;
    std::optional<std::uint32_t> control;
    std::optional<std::uint32_t> status;

    static BaseDefense forSite(const GlobalUnitData &sample, Team receiver, Team site)
    {
        return {site, site == receiver,
                site == Team::Red ? sample.outpost_R_status : sample.outpost_B_status,
                site == receiver ? sample.base_status : sample.enemy_base_status};
    }

    // §5.6.1: temporary control does not satisfy the 100% defense condition.
    std::optional<bool> expected() const
    {
        if (!control || *control < 1 || *control > 4) return std::nullopt;
        return *control == (allied ? 1u : 4u);
    }

    std::optional<bool> reported() const
    {
        if (!status || *status > 2) return std::nullopt;
        return *status == 0;
    }
};

} // namespace rm27::domain
