#pragma once

#include "DisplayText.h"

#include <QVariantMap>

namespace rm27::presentation {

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
