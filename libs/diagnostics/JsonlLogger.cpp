#include "JsonlLogger.h"

#include <QCoreApplication>
#include <QDateTime>
#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>

namespace rm27::diagnostics {

bool JsonlLogger::open(const QString &path, qint64 partLimitBytes)
{
    for (auto &file : files_) {
        file.close();
    }
    if (partLimitBytes < 0) {
        error_ = QStringLiteral("日志分卷大小不能为负数");
        return false;
    }
    const QString directory = QFileInfo(path).absolutePath();
    if (!QDir().mkpath(directory)) {
        error_ = QStringLiteral("无法创建日志目录：%1").arg(directory);
        return false;
    }
    error_.clear();
    path_ = path;
    partLimitBytes_ = partLimitBytes;
    part_ = 0;
    return preparePart(part_);
}

bool JsonlLogger::preparePart(qint64 part)
{
    const int slot = static_cast<int>(part % partCount);
    auto &file = files_[slot];
    if (file.isOpen()) {
        // 只截短本次独占新建且仍持有句柄的文件，避免按路径删除同名历史记录。
        if (file.resize(0) && file.seek(0)) {
            return true;
        }
        error_ = QStringLiteral("无法轮转日志 %1：%2").arg(file.fileName(), file.errorString());
        return false;
    }

    file.setFileName(slot == 0 ? path_ : path_ + '.' + QString::number(slot));
    const auto creation = partLimitBytes_ > 0 ? QIODevice::NewOnly : QIODevice::Append;
    if (!file.open(QIODevice::WriteOnly | QIODevice::Unbuffered | creation)) {
        error_ = QStringLiteral("无法打开日志 %1：%2").arg(file.fileName(), file.errorString());
        return false;
    }
    return true;
}

bool JsonlLogger::write(const QString &level, const QString &event, const QString &detail)
{
    if (!files_.front().isOpen()) {
        if (error_.isEmpty()) {
            error_ = QStringLiteral("尚未打开日志");
        }
        return false;
    }
    QJsonObject record{
        {"timestamp", QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs)},
        {"level", level},
        {"event", event},
        {"detail", detail}
    };
    const auto encode = [&](qint64 part) {
        if (partLimitBytes_ > 0) {
            record.insert(QStringLiteral("part"), part);
            record.insert(QStringLiteral("build"), QCoreApplication::applicationVersion());
        }
        return QJsonDocument(record).toJson(QJsonDocument::Compact) + '\n';
    };

    QByteArray line = encode(part_);
    if (partLimitBytes_ > 0 && line.size() > partLimitBytes_ - files_[part_ % partCount].pos()) {
        // 卷号进位也会改变字节数。先确认能放下完整行，再回收最旧一卷。
        line = encode(part_ + 1);
        if (line.size() > partLimitBytes_) {
            error_ = QStringLiteral("单条日志超过分卷容量 %1 字节").arg(partLimitBytes_);
            return false;
        }
        if (!preparePart(part_ + 1)) {
            return false;
        }
        ++part_;
    }

    auto &file = files_[part_ % partCount];
    if (file.write(line) != line.size() || !file.flush()) {
        error_ = QStringLiteral("写入日志失败 %1：%2").arg(file.fileName(), file.errorString());
        return false;
    }
    return true;
}

QString JsonlLogger::errorString() const
{
    return error_;
}

} // namespace rm27::diagnostics
