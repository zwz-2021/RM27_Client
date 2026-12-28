#include "DisplayMetrics.h"

#ifdef Q_OS_WIN
#include <QtCore/qt_windows.h>
#endif

namespace rm27::client {

QSize DisplayMetrics::pixelSize(const QString &screenName) const
{
#ifdef Q_OS_WIN
    // 非整数缩放下 Qt 的逻辑宽高已经取整，乘缩放比例不能精确还原桌面像素。
    if (!screenName.isEmpty()) {
        DEVMODEW mode{};
        mode.dmSize = sizeof(mode);
        const auto name = screenName.toStdWString();
        if (EnumDisplaySettingsW(name.c_str(), ENUM_CURRENT_SETTINGS, &mode)) {
            return {static_cast<int>(mode.dmPelsWidth), static_cast<int>(mode.dmPelsHeight)};
        }
    }
#else
    Q_UNUSED(screenName)
#endif
    return {};
}

} // namespace rm27::client
