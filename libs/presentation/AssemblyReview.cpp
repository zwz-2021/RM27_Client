#include "ClientViewModel.h"

#include "DecimalInput.h"
#include "domain/AssemblyProtection.h"

namespace rm27::presentation {

QVariantMap ClientViewModel::assemblyProtectionReview() const
{
    const auto record = session_.assemblyProtection();
    QVariantMap values{
        {QStringLiteral("limitMs"), domain::assemblyProtectionLimitMs},
        {QStringLiteral("known"), record.has_value()}
    };
    if (!record) {
        return values;
    }

    // 只展示最后一次核对的时刻和余额，UI 刷新不能据此自行走时。
    const auto last = record->lastObservation();
    values.insert(QStringLiteral("elapsedMs"), last.elapsedMs);
    values.insert(QStringLiteral("highestSuccess"), last.highestSuccess);
    values.insert(QStringLiteral("assembling"), last.assembling);
    values.insert(QStringLiteral("zoneActive"), last.zoneActive);
    values.insert(QStringLiteral("usedMs"), record->usedMs());
    values.insert(QStringLiteral("remainingMs"), record->remainingMs());
    return values;
}

QString ClientViewModel::recordAssemblyProtection(const QString &context, const QString &elapsedMs,
                                                  int highestSuccess, bool assembling, bool zoneActive,
                                                  const QString &baselineUsedMs)
{
    const auto time = decimalInput(elapsedMs);
    if (!time || highestSuccess < 0 || highestSuccess > static_cast<int>(domain::maxAssemblyDifficulty)) {
        return QStringLiteral("请填写本局比赛已用毫秒，并明确是否已成功及最高难度。");
    }

    std::optional<qint64> usedMs;
    if (!baselineUsedMs.trimmed().isEmpty()) {
        usedMs = decimalInput(baselineUsedMs);
        if (!usedMs) {
            return QStringLiteral("基准已用时间须填非负整数毫秒。");
        }
    }
    const domain::AssemblyObservation at{*time, static_cast<unsigned>(highestSuccess), assembling, zoneActive};
    return session_.recordAssemblyProtection(context.toULongLong(), at, usedMs);
}

QString ClientViewModel::clearAssemblyProtection(const QString &context)
{
    return session_.clearAssemblyProtection(context.toULongLong());
}

} // namespace rm27::presentation
