#pragma once

#include <QString>
#include <QVariantMap>

namespace rm27::presentation {

// 仅表示本机观察到的一项接收结果。独立行键和状态码供 QML 使用，原因供操作手查看。
struct ReceiveCheck {
    QString state;
    QString reason;

    QVariantMap row(const QString &id, const QString &label) const;
};

} // namespace rm27::presentation
