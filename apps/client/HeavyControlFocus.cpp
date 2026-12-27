#include "HeavyControlFocus.h"

#include "application/ClientSession.h"

#include <QEvent>
#include <QGuiApplication>
#include <QPointer>
#include <QWindow>

namespace rm27::client {
namespace {

// 先处理失焦事件。嵌套事件循环可能在 focusWindowChanged 发出前就恢复窗口。
class FocusLossFilter final : public QObject {
public:
    explicit FocusLossFilter(application::ClientSession &session)
        : QObject(&session), input_(session.heavyControlInput())
    {
    }

    bool eventFilter(QObject *, QEvent *event) override
    {
        if (event->type() == QEvent::FocusOut || event->type() == QEvent::Hide) {
            input_.setFocused(false);
        }
        return false;
    }

private:
    application::HeavyControlInput &input_;
};

bool workbenchFocused(const QPointer<QWindow> &target)
{
    return target && target->isVisible() && target->visibility() != QWindow::Minimized
        && QGuiApplication::applicationState() == Qt::ApplicationActive
        && QGuiApplication::focusWindow() == target.data();
}

} // namespace

void bindHeavyControlFocus(QGuiApplication &app, QWindow &window, application::ClientSession &session)
{
    const auto hasFocus = [target = QPointer<QWindow>(&window)] {
        return workbenchFocused(target);
    };
    auto &input = session.heavyControlInput();
    input.setFocusProbe(hasFocus);
    window.installEventFilter(new FocusLossFilter(session));

    const auto update = [hasFocus, &input] {
        input.setFocused(hasFocus());
    };
    QObject::connect(&app, &QGuiApplication::focusWindowChanged, &session, update);
    QObject::connect(&app, &QGuiApplication::applicationStateChanged, &session, update);
    QObject::connect(&window, &QWindow::visibilityChanged, &session, update);
    QObject::connect(&window, &QObject::destroyed, &session, [&input] { input.setFocused(false); });
    update();
}

} // namespace rm27::client
