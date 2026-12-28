#pragma once

#include <QFile>
#include <QString>

#include <array>

namespace rm27::diagnostics {

// 由调用方在同一线程打开和追加写入。每条记录使用 UTC 毫秒时间戳并立即刷新。
// open 或 write 返回 false 时，从 errorString 获取最近的失败原因。
class JsonlLogger {
public:
    // 0 沿用单文件追加。传入正数时为本次会话新建文件，按字节限制三卷循环写入。
    // 分卷按记录中的 part 升序拼接，不能依赖文件后缀判断先后。
    bool open(const QString &path, qint64 partLimitBytes = 0);
    bool write(const QString &level, const QString &event, const QString &detail = {});
    QString errorString() const;

private:
    static constexpr int partCount = 3;
    bool preparePart(qint64 part);

    std::array<QFile, partCount> files_;
    QString path_;
    qint64 partLimitBytes_ = 0;
    qint64 part_ = 0;
    QString error_;
};

} // namespace rm27::diagnostics
