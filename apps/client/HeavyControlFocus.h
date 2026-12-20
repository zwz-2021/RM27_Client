#pragma once

class QGuiApplication;
class QWindow;

namespace rm27::application { class ClientSession; }

namespace rm27::client {

// Bind once to the workbench. The controller source is enabled separately.
void bindHeavyControlFocus(QGuiApplication &app, QWindow &window, application::ClientSession &session);

} // namespace rm27::client
