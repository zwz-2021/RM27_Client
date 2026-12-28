#pragma once

#include "domain/OperationGrants.h"

#include <QVariantList>
#include <QVariantMap>

namespace rm27::presentation {

// 选机页读已保存的清单，工作台读本次会话。登记状态独立于实时身份和操作条件。
template<class IsConfigured>
QVariantList permissionRows(domain::OperatorSeat seat, IsConfigured isConfigured)
{
    QVariantList rows;
    for (const auto &spec : domain::operationSpecs) {
        if (spec.seat != seat) {
            continue;
        }
        rows.append(QVariantMap{
            {QStringLiteral("key"), QString::fromLatin1(spec.key)},
            {QStringLiteral("title"), QString::fromUtf8(spec.title)},
            {QStringLiteral("configured"), isConfigured(spec.action)},
            {QStringLiteral("protocolReady"), spec.protocolGap == nullptr},
            {QStringLiteral("protocolGap"), spec.protocolGap ? QString::fromUtf8(spec.protocolGap) : QString{}}
        });
    }
    return rows;
}

} // namespace rm27::presentation
