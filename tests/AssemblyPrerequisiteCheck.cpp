// AT-018/046. Rules §5.4.3 (before table 5-11 and table 5-12), communication §2.2.5.
#include "domain/AssemblyPrerequisite.h"
#include "protocol/BasicCodec.h"
#include <array>
#include <cstdint>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <variant>

namespace {
using namespace rm27::domain;
using Result = AssemblyPrerequisite;
using Completion = AssemblyLevelFourCompletion;
using Row = std::array<Result, 4>;
constexpr Row unknown{Result::NotRequired, Result::Unknown, Result::Unknown, Result::Unknown};
constexpr Row one{Result::NotRequired, Result::Met, Result::NotMet, Result::NotMet};
constexpr Row two{Result::NotRequired, Result::Met, Result::Met, Result::NotMet};
constexpr Row allMet{Result::NotRequired, Result::Met, Result::Met, Result::Met};

void expect(const LogisticsData *report, const Row &row, Completion completion, const char *hex)
{
    if (assemblyLevelFourCompletion(report) != completion)
        throw std::runtime_error(std::string("wrong level four completion with logistics [") + hex + "]");
    const auto check = [&](std::uint32_t target, Result expected) {
        if (assemblyPrerequisite(target, report) != expected)
            throw std::runtime_error(std::string("wrong prerequisite for target ") + std::to_string(target)
                                     + " with logistics [" + hex + "]");
    };
    for (std::uint32_t i = 0; i < row.size(); ++i) check(i + 1, row[i]);
    for (const auto target : {0u, 5u, 257u, UINT32_MAX}) check(target, Result::Unknown);
}

void reports()
{
    // Columns are target difficulties 1 to 4. Field 3 is the highest completed
    // difficulty. Fields 1, 2 and 4 cannot substitute for a missing completion.
    struct Sample {
        const char *hex;
        std::optional<std::uint32_t> level;
        Row expected;
        Completion completion;
    };
    constexpr Sample samples[] = {
        {"", std::nullopt, unknown, Completion::Unknown},
        {"080410032002", std::nullopt, unknown, Completion::Unknown},
        {"1800", 0, unknown, Completion::Unknown},
        {"1801", 1, one, Completion::NotCompleted},
        {"1802", 2, two, Completion::NotCompleted},
        // The same four prerequisite readings survive a correction from four to three.
        {"1803", 3, allMet, Completion::NotCompleted},
        {"1804", 4, allMet, Completion::Completed},
        {"0801100218032001", 3, allMet, Completion::NotCompleted},
        {"0801100218042001", 4, allMet, Completion::Completed},
        // The next report corrects four down to one, despite the other fields.
        {"0804100318012002", 1, one, Completion::NotCompleted},
        {"1805", 5, unknown, Completion::Unknown},
        {"188102", 257, unknown, Completion::Unknown},
        // Narrowing either of these uint32 values would falsely report level four.
        {"188402", 260, unknown, Completion::Unknown},
        {"18848004", 65540, unknown, Completion::Unknown},
        {"18ffffffff0f", UINT32_MAX, unknown, Completion::Unknown},
        {"1804", 4, allMet, Completion::Completed},
    };
    const auto topic = QStringLiteral("GlobalLogisticsStatus");
    expect(nullptr, unknown, Completion::Unknown, "no report");
    for (const auto &sample : samples) {
        const auto bytes = QByteArray::fromHex(sample.hex);
        const auto decoded = rm27::protocol::decode(topic, bytes);
        if (!decoded.message) throw std::runtime_error(std::string("failed to decode ") + sample.hex);
        const auto &report = std::get<LogisticsData>(*decoded.message);
        if (report.tech_level != sample.level)
            throw std::runtime_error(std::string("wrong raw tech_level for ") + sample.hex);
        expect(&report, sample.expected, sample.completion, sample.hex);
        const auto encoded = rm27::protocol::encode(*decoded.message);
        if (!encoded.error.isEmpty() || encoded.topic != topic || encoded.payload != bytes)
            throw std::runtime_error(std::string("changed logistics fields for ") + sample.hex);
    }
    expect(nullptr, unknown, Completion::Unknown, "expired");
}
} // namespace

int main()
{
    try {
        reports();
        std::cout << "PASS: assembly prerequisites, level four completion, corrections and unknowns.\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
