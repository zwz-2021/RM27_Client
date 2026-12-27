#pragma once

#include "FieldBounds.h"

#include <cmath>
#include <cstdint>
#include <optional>
#include <string>

namespace rm27::domain {

// §2.2.17～18 两个方向的字段含义一致。范围不说明分发结果，字节排列也不代表发送授权。
inline constexpr int mapClickRecipientBytes = 7;
enum class MarkerScope { Missing, Designated, WithoutSentry, WithSentry, Unknown };
enum class RecipientLayout { Missing, InvalidSize, AllZero, Padded, Full, InvalidPadding };
enum class MarkerKind { Missing, Attack, Defense, Alert, Custom, Unknown };
enum class MarkerMode { Missing, Map, Opponent, Unknown };
enum class MarkerPointIssue { NotMap, MissingCoordinate, NonFinite, OutsideField };

inline MarkerScope mapClickScope(std::optional<std::uint32_t> scope)
{
    if (!scope) {
        return MarkerScope::Missing;
    }
    switch (*scope) {
    case 0: return MarkerScope::Designated;
    case 1: return MarkerScope::WithoutSentry;
    case 2: return MarkerScope::WithSentry;
    default: return MarkerScope::Unknown;
    }
}

inline RecipientLayout mapClickLayout(const std::optional<std::string> &recipients)
{
    if (!recipients) {
        return RecipientLayout::Missing;
    }
    const auto &bytes = *recipients;
    if (bytes.size() != mapClickRecipientBytes) {
        return RecipientLayout::InvalidSize;
    }
    const auto padding = bytes.find('\0');
    if (padding == std::string::npos) {
        return RecipientLayout::Full;
    }
    if (bytes.find_first_not_of('\0', padding) != std::string::npos) {
        return RecipientLayout::InvalidPadding;
    }
    return padding == 0 ? RecipientLayout::AllZero : RecipientLayout::Padded;
}

// 线上字段名沿用原文。第 3 字段 mode 选图标类型，第 6 字段 type 选坐标或敌方目标。
inline MarkerKind mapClickKind(std::optional<std::uint32_t> mode)
{
    if (!mode) {
        return MarkerKind::Missing;
    }
    switch (*mode) {
    case 1: return MarkerKind::Attack;
    case 2: return MarkerKind::Defense;
    case 3: return MarkerKind::Alert;
    case 4: return MarkerKind::Custom;
    default: return MarkerKind::Unknown;
    }
}

inline MarkerMode mapClickMode(std::optional<std::uint32_t> type)
{
    if (!type) {
        return MarkerMode::Missing;
    }
    switch (*type) {
    case 1: return MarkerMode::Map;
    case 2: return MarkerMode::Opponent;
    default: return MarkerMode::Unknown;
    }
}

inline std::optional<char> mapClickIcon(std::uint32_t code)
{
    if ((code >= 'C' && code <= 'L') || code == 'N' || code == 'O' || (code >= 'Q' && code <= 'Z')) {
        return static_cast<char>(code);
    }
    return std::nullopt;
}

inline std::optional<MarkerPointIssue> mapClickPointIssue(std::optional<float> xMetres,
                                                         std::optional<float> yMetres)
{
    if (!xMetres || !yMetres) {
        return MarkerPointIssue::MissingCoordinate;
    }
    if (!std::isfinite(*xMetres) || !std::isfinite(*yMetres)) {
        return MarkerPointIssue::NonFinite;
    }
    if (!insideFieldMetres(*xMetres, *yMetres)) {
        return MarkerPointIssue::OutsideField;
    }
    return std::nullopt;
}

} // namespace rm27::domain
