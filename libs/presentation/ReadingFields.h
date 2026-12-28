#pragma once

#include "DisplayText.h"

#include <QVariantMap>

#include <cstdint>
#include <optional>
#include <type_traits>

namespace rm27::presentation {

// 未填字段不写键，false 和数值 0 均保留。QML 的 Number 无法精确表示所有 64 位金币数。
template<class T>
void addField(QVariantMap &fields, const QString &key, const std::optional<T> &value)
{
    if (!value) {
        return;
    }
    if constexpr (std::is_same_v<T, std::uint64_t>) {
        fields.insert(key, QString::number(static_cast<qulonglong>(*value)));
    } else {
        fields.insert(key, QVariant::fromValue(*value));
    }
}

// UI 只取得当前有效字段的副本。receivedAtMs 为本地单调时钟毫秒，未收为 -1。
// 过期仍展示接收状态，旧值只留在会话供诊断，不再交给业务页面。
template<class T, class Write>
QVariantMap readingFields(const domain::BasicSample<T> &sample, Write write)
{
    const T *value = fresh(sample);
    QVariantMap fields{
        {QStringLiteral("received"), sample.value.has_value()},
        {QStringLiteral("stale"), sample.stale},
        {QStringLiteral("available"), value != nullptr},
        {QStringLiteral("receivedAtMs"), static_cast<qlonglong>(sample.receivedAtMs)}
    };
    if (value) {
        write(fields, *value);
    }
    return fields;
}

} // namespace rm27::presentation
