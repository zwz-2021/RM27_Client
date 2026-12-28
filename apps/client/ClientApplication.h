#pragma once

class QGuiApplication;

namespace rm27::client {

// 在 GUI 主线程调用一次，每次确认后持有独立会话至重选或退出。QML 加载失败返回 1，否则返回事件循环退出码。
class ClientApplication {
public:
    static int run(QGuiApplication &app);
};

} // namespace rm27::client
