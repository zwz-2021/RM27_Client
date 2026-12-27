#pragma once

#include "MatchData.h"

namespace rm27::domain {

// 通信 §2.2.4 的前哨位置固定，控制方与基地状态按接收席位区分己敌。
// 只取同一份全局同步，事件 5～8、13 不能覆盖周期读数。
struct BaseDefense {
    enum class Control : std::uint32_t {
        AlliedFull = 1, AlliedTemporary = 2, OpponentTemporary = 3, OpponentFull = 4
    };
    enum class Status : std::uint32_t {
        FullDefense = 0, ArmorClosed = 1, ArmorOpen = 2
    };

    Team site;
    bool allied;
    std::optional<std::uint32_t> control;
    std::optional<std::uint32_t> status;

    static BaseDefense forSite(const GlobalUnitData &sample, Team receiver, Team site)
    {
        const bool allied = site == receiver;
        const auto outpost = site == Team::Red ? sample.outpost_R_status : sample.outpost_B_status;
        const auto base = allied ? sample.base_status : sample.enemy_base_status;
        return {site, allied, outpost, base};
    }

    static std::optional<Control> controlState(std::optional<std::uint32_t> code)
    {
        if (!code) {
            return std::nullopt;
        }
        const auto state = static_cast<Control>(*code);
        switch (state) {
        case Control::AlliedFull:
        case Control::AlliedTemporary:
        case Control::OpponentTemporary:
        case Control::OpponentFull:
            return state;
        }
        return std::nullopt;
    }

    // §5.6.1 原属方完全控制本色前哨才有 100% 防御增益。临时控制不满足条件。
    std::optional<bool> expected() const
    {
        const auto state = controlState(control);
        if (!state) {
            return std::nullopt;
        }
        return *state == (allied ? Control::AlliedFull : Control::OpponentFull);
    }

    // 只解释 100% 防御增益。状态 0 不报告护甲位置，未知码保留原值。
    std::optional<bool> reported() const
    {
        if (!status) {
            return std::nullopt;
        }
        switch (static_cast<Status>(*status)) {
        case Status::FullDefense: return true;
        case Status::ArmorClosed:
        case Status::ArmorOpen: return false;
        }
        return std::nullopt;
    }
};

} // namespace rm27::domain
