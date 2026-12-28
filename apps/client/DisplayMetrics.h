#pragma once

#include <QObject>
#include <QSize>
#include <QString>

namespace rm27::client {

// UI 线程按 Qt 屏幕名称只读查询当前桌面模式。空尺寸表示无法取得像素数。
class DisplayMetrics final : public QObject {
    Q_OBJECT
public:
    using QObject::QObject;
    Q_INVOKABLE QSize pixelSize(const QString &screenName) const;
};

} // namespace rm27::client
