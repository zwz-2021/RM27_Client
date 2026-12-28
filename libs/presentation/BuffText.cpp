#include "ClientViewModel.h"

#include "DisplayText.h"
#include "ReadingFields.h"

#include <utility>

namespace rm27::presentation {

namespace {

struct BuffDisplay {
    QString label;
    QString level;
};

// 通信 §2.2.14 等级带符号。兑换、地形和未定义类型保留上报值，不补百分号。
BuffDisplay describeBuff(const domain::Buff &buff)
{
    BuffDisplay display;
    QString suffix;
    switch (buff.buff_type.value_or(0)) {
    case 1:
        display.label = QStringLiteral("攻击");
        suffix = QStringLiteral("%");
        break;
    case 2:
        display.label = buff.buff_level.value_or(0) < 0 ? QStringLiteral("防御（易伤）") : QStringLiteral("防御");
        suffix = QStringLiteral("%");
        break;
    case 3:
        display.label = QStringLiteral("热量冷却增量");
        suffix = QStringLiteral("/s");
        break;
    case 4:
        display.label = QStringLiteral("底盘功率");
        suffix = QStringLiteral("%");
        break;
    case 5:
        display.label = QStringLiteral("回血");
        suffix = QStringLiteral("%");
        break;
    case domain::BuffReadings::exchangeType:
        display.label = QStringLiteral("可兑换允许发弹量");
        break;
    case 7:
        display.label = QStringLiteral("地形跨越（预备）");
        break;
    default:
        break; // 未定义时由各席位保留原来的诊断用语。
    }
    display.level = buff.buff_level ? number(buff.buff_level) + suffix : QStringLiteral("未提供");
    return display;
}

QString reportedSeconds(std::optional<std::uint32_t> seconds)
{
    return seconds ? QStringLiteral("%1 秒").arg(*seconds) : QStringLiteral("未提供");
}

QString estimatedTime(const domain::BuffReading &reading)
{
    if (!reading.remainingSeconds) {
        return {};
    }
    return *reading.remainingSeconds == 0 ? QStringLiteral(" · 本地估时已到，等待同步")
        : QStringLiteral(" · 预计还剩 %1 秒").arg(*reading.remainingSeconds);
}

void appendHeavyBuff(QStringList &lines, const domain::BuffReading &reading)
{
    const auto &sample = reading.sample;
    if (!sample.value || sample.value->buff_type == domain::BuffReadings::exchangeType) {
        return; // 兑换增益单独列在报价旁。
    }
    const auto &buff = *sample.value;
    auto display = describeBuff(buff);
    if (display.label.isEmpty()) {
        display.label = buff.buff_type ? QStringLiteral("未知增益 %1").arg(*buff.buff_type)
                                       : QStringLiteral("增益类型未提供");
    }
    const auto row = QStringLiteral("%1 %2 · 上报剩余 %3，最大 %4")
        .arg(display.label, display.level, reportedSeconds(buff.buff_left_time), reportedSeconds(buff.buff_max_time));
    lines.append(sample.stale ? QStringLiteral("同步超时 · ") + row : row + estimatedTime(reading));
}

template<class Visit>
void visitBuffs(const domain::BuffReadings &buffs, Visit visit)
{
    for (std::size_t i = 0; i < buffs.byType.size(); ++i) {
        visit(QString::number(i + 1), buffs.byType[i]);
    }
    visit(QStringLiteral("other"), buffs.other);
}

void writeBuffValues(QVariantMap &fields, const domain::Buff &buff, std::optional<std::uint32_t> remainingSeconds)
{
    addField(fields, QStringLiteral("type"), buff.buff_type);
    addField(fields, QStringLiteral("levelValue"), buff.buff_level);
    addField(fields, QStringLiteral("maxSeconds"), buff.buff_max_time);
    addField(fields, QStringLiteral("reportedSeconds"), buff.buff_left_time);
    addField(fields, QStringLiteral("estimatedSeconds"), remainingSeconds);
}

void appendBuffRow(QVariantList &rows, const domain::BuffReading &reading, const QString &key)
{
    if (!reading.sample.value) {
        return;
    }
    const auto &buff = *reading.sample.value;
    auto display = describeBuff(buff);
    if (display.label.isEmpty()) {
        display.label = buff.buff_type ? QStringLiteral("未知类型 %1").arg(*buff.buff_type)
                                       : QStringLiteral("类型未提供");
    }

    const auto report = QStringLiteral("上报剩余 %1  ·  最大 %2")
        .arg(reportedSeconds(buff.buff_left_time), reportedSeconds(buff.buff_max_time));
    QString estimate = QStringLiteral("未估算");
    if (reading.remainingSeconds) {
        estimate = *reading.remainingSeconds == 0 ? QStringLiteral("估算已用尽")
            : QStringLiteral("估算剩余 %1").arg(reportedSeconds(reading.remainingSeconds));
    }
    const bool stale = reading.sample.stale;
    QVariantMap row{
        {QStringLiteral("key"), key}, {QStringLiteral("label"), display.label},
        {QStringLiteral("level"), display.level}, {QStringLiteral("report"), report},
        {QStringLiteral("estimate"), estimate}, {QStringLiteral("stale"), stale},
        {QStringLiteral("status"), stale ? QStringLiteral("同步超时") : QStringLiteral("已收到")}
    };

    writeBuffValues(row, buff, reading.remainingSeconds);
    rows.append(std::move(row));
}

} // namespace

QVariantMap ClientViewModel::buffReadings() const
{
    QVariantMap readings;
    const auto append = [&readings](const QString &key, const domain::BuffReading &reading) {
        if (!reading.sample.value) {
            return;
        }
        readings.insert(key, readingFields(reading.sample, [&reading](QVariantMap &fields, const auto &buff) {
            addField(fields, QStringLiteral("robotId"), buff.robot_id);
            writeBuffValues(fields, buff, reading.remainingSeconds);
        }));
    };

    // 未知类型与缺类型共用诊断位。只输出实收记录，过期时只提供时效信息。
    visitBuffs(session_.basicState().buffs, append);
    return readings;
}

QString ClientViewModel::heavyBuffText() const
{
    if (!heavySeat() || !session_.draftGeneration()) {
        return {};
    }
    const auto &buffs = session_.basicState().buffs;
    QStringList lines;
    for (const auto &reading : buffs.byType) {
        appendHeavyBuff(lines, reading);
    }
    appendHeavyBuff(lines, buffs.other);
    return lines.join(QLatin1Char('\n'));
}

QString ClientViewModel::exchangeBuffText() const
{
    if (!heavySeat() || !session_.draftGeneration()) {
        return {};
    }
    const auto &reading = session_.basicState().exchangeBuff();
    const auto &sample = reading.sample;
    const auto title = QStringLiteral("允许发弹量兑换增益 · ");
    if (!sample.value) {
        return title + QStringLiteral("未收到本机上报");
    }
    if (sample.stale) {
        return title + QStringLiteral("数据已过期，等待新上报");
    }
    const auto &buff = *sample.value;
    return title + QStringLiteral("上报值 %1，剩余 %2，最大剩余 %3")
        .arg(describeBuff(buff).level, reportedSeconds(buff.buff_left_time), reportedSeconds(buff.buff_max_time))
        + estimatedTime(reading);
}

void ClientViewModel::refreshBuffRows()
{
    QVariantList rows;
    if (infantrySeat()) {
        visitBuffs(session_.basicState().buffs, [&rows](const auto &key, const auto &reading) {
            appendBuffRow(rows, reading, key);
        });
    }
    // 高频遥测未改变增益时，保留界面上已有的行。
    if (rows != buffRows_) {
        buffRows_ = std::move(rows);
        emit buffRowsChanged();
    }
}

} // namespace rm27::presentation
