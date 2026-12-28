#pragma once

#include <QString>
#include <optional>

namespace rm27::presentation {

// 操作手填写的数量和时刻只接受十进制整数，空值、越界与显式零分开处理。
inline std::optional<quint32> decimalInput(const QString &input)
{
    const auto text = input.trimmed();
    for (const auto digit : text) {
        if (digit < QLatin1Char('0') || digit > QLatin1Char('9')) {
            return std::nullopt;
        }
    }
    bool ok = false;
    const auto value = text.toUInt(&ok, 10);
    return ok ? std::optional<quint32>{value} : std::nullopt;
}

} // namespace rm27::presentation
