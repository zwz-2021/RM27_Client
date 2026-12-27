#pragma once

#include <QFile>
#include <QString>

namespace rm27::diagnostics {

// 由调用方在同一线程打开和追加写入。每条记录使用 UTC 毫秒时间戳并立即刷新。
// open 或 write 返回 false 时，从 errorString 获取最近的失败原因。
class JsonlLogger {
public:
    bool open(const QString &path);
    bool write(const QString &level, const QString &event, const QString &detail = {});
    QString errorString() const;

private:
    QFile file_;
    QString error_;
};

} // namespace rm27::diagnostics
