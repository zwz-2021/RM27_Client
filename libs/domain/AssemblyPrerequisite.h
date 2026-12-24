#pragma once

#include "BasicData.h"

namespace rm27::domain {

enum class AssemblyPrerequisite { Unknown, NotRequired, Met, NotMet };

// Rules §5.4.3, before table 5-11. This checks prior success only, not
// the time limit, reported selectable difficulty or permission to act.
constexpr AssemblyPrerequisite assemblyPrerequisite(std::uint32_t targetDifficulty,
                                                    const LogisticsData *freshLogistics)
{
    if (targetDifficulty == 1) return AssemblyPrerequisite::NotRequired;
    if (targetDifficulty < 2 || targetDifficulty > 4 || !freshLogistics)
        return AssemblyPrerequisite::Unknown;

    // §2.2.5 reports the highest completed difficulty. No zero code is defined.
    const auto completed = freshLogistics->tech_level;
    if (!completed || *completed < 1 || *completed > 4) return AssemblyPrerequisite::Unknown;
    return *completed >= targetDifficulty - 1 ? AssemblyPrerequisite::Met : AssemblyPrerequisite::NotMet;
}

} // namespace rm27::domain
