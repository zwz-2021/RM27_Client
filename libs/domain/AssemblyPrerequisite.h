#pragma once

#include "BasicData.h"
#include <cstdint>
#include <optional>

namespace rm27::domain {

enum class AssemblyPrerequisite { Unknown, NotRequired, Met, NotMet };
enum class AssemblyLevelFourCompletion { Unknown, NotCompleted, Completed };

// Communication §2.2.5 reports the highest successful assembly. Zero has
// no defined meaning. A correction can lower the reported difficulty.
constexpr std::optional<std::uint32_t> highestCompletedAssemblyDifficulty(const LogisticsData *freshLogistics)
{
    if (!freshLogistics) return std::nullopt;
    const auto level = freshLogistics->tech_level;
    if (!level || *level < 1 || *level > 4) return std::nullopt;
    return level;
}

// Rules §5.4.3, before table 5-11. This checks prior success only, not
// the time limit, reported selectable difficulty or permission to act.
constexpr AssemblyPrerequisite assemblyPrerequisite(std::uint32_t targetDifficulty,
                                                    const LogisticsData *freshLogistics)
{
    if (targetDifficulty == 1) return AssemblyPrerequisite::NotRequired;
    if (targetDifficulty < 2 || targetDifficulty > 4) return AssemblyPrerequisite::Unknown;

    const auto completed = highestCompletedAssemblyDifficulty(freshLogistics);
    if (!completed) return AssemblyPrerequisite::Unknown;
    return *completed >= targetDifficulty - 1 ? AssemblyPrerequisite::Met : AssemblyPrerequisite::NotMet;
}

// Rules §5.4.3, table 5-12. Level four can be completed only once per
// round. A lower record alone does not give permission to attempt it.
constexpr AssemblyLevelFourCompletion assemblyLevelFourCompletion(const LogisticsData *freshLogistics)
{
    const auto completed = highestCompletedAssemblyDifficulty(freshLogistics);
    if (!completed) return AssemblyLevelFourCompletion::Unknown;
    return *completed == 4 ? AssemblyLevelFourCompletion::Completed : AssemblyLevelFourCompletion::NotCompleted;
}

} // namespace rm27::domain
