#pragma once

class QGuiApplication;
class QWindow;

namespace rm27::application {
class ClientSession;
}

namespace rm27::client {

// 在 GUI 线程为工作台绑定一次。会话拥有过滤器，窗口销毁即清空输入，输入源另行启用。
void bindHeavyControlFocus(QGuiApplication &app, QWindow &window, application::ClientSession &session);

} // namespace rm27::client
