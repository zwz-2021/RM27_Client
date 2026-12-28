#include "SentryModeText.h"

#include "domain/SentryIntervention.h"

namespace rm27::presentation {
namespace {

using Mode = domain::SentryControlMode;
using Report = domain::SentryModeReport;

struct ModeStatus {
    QString key;
    QString text;
};

ModeStatus describeReport(const Report &report)
{
    switch (report.state) {
    case Report::State::Unavailable: return {QStringLiteral("unavailable"), QStringLiteral("等待本席身份")};
    case Report::State::Denied: return {QStringLiteral("denied"), QStringLiteral("方式同步被拒订")};
    case Report::State::Waiting: return {QStringLiteral("waiting"), QStringLiteral("未收到方式同步")};
    case Report::State::Expired: return {QStringLiteral("expired"), QStringLiteral("方式同步已过期")};
    case Report::State::Received: break;
    }
    if (!report.code) {
        return {QStringLiteral("missing"), QStringLiteral("本包未提供方式")};
    }
    if (report.mode() == Mode::Unverified) {
        return {QStringLiteral("unknown"), QStringLiteral("方式未知码 %1").arg(*report.code)};
    }
    auto text = sentryModeLabel(report.mode());
    if (report.comparableMode() == Mode::Unverified) {
        text += QStringLiteral("（局次或归属待核）");
    }
    return {QStringLiteral("received"), text};
}

} // namespace

QString sentryModeKey(Mode mode)
{
    switch (mode) {
    case Mode::Automatic: return QStringLiteral("automatic");
    case Mode::SemiAutomatic: return QStringLiteral("semiAutomatic");
    case Mode::Unverified: return {};
    }
    return {};
}

Mode parseSentryMode(const QString &key)
{
    if (key == sentryModeKey(Mode::Automatic)) {
        return Mode::Automatic;
    }
    if (key == sentryModeKey(Mode::SemiAutomatic)) {
        return Mode::SemiAutomatic;
    }
    return Mode::Unverified;
}

QString sentryModeLabel(Mode mode)
{
    switch (mode) {
    case Mode::Automatic: return QStringLiteral("自动");
    case Mode::SemiAutomatic: return QStringLiteral("半自动");
    case Mode::Unverified: return QStringLiteral("未核实");
    }
    return {};
}

QVariantMap sentryModeFields(const Report &report)
{
    const auto status = describeReport(report);
    QVariantMap fields{
        {QStringLiteral("state"), status.key},
        {QStringLiteral("text"), status.text},
        {QStringLiteral("mode"), sentryModeKey(report.mode())},
        {QStringLiteral("sameRound"), report.sameRound},
        {QStringLiteral("includesPerformance"), report.includesPerformance},
        {QStringLiteral("comparableMode"), sentryModeKey(report.comparableMode())}
    };
    if (report.code) {
        fields.insert(QStringLiteral("code"), *report.code);
    }
    if (const auto fee = domain::SentryIntervention::surcharge(report.comparableMode())) {
        fields.insert(QStringLiteral("surchargeCoins"), *fee);
    }
    return fields;
}

} // namespace rm27::presentation
