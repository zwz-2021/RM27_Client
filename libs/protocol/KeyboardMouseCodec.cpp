#include "BasicCodec.h"

#include "OptionalScalar.h"
#include "RequestEncoding.h"
#include "rm27_base.pb.h"

namespace rm27::protocol {

EncodeResult encodeKeyboardMouseControl(const domain::KeyboardMouseControl &control)
{
    if (control.keys && *control.keys > domain::KeyboardMouseControl::allowedKeys) {
        return {{}, {}, QStringLiteral("KeyboardMouseControl 只允许发送键盘位 0 至 15。")};
    }
    wire::KeyboardMouseControl request;
    if (control.mouseX) {
        request.set_mouse_x(*control.mouseX);
    }
    if (control.mouseY) {
        request.set_mouse_y(*control.mouseY);
    }
    if (control.wheel) {
        request.set_mouse_z(*control.wheel);
    }
    if (control.leftDown) {
        request.set_left_button_down(*control.leftDown);
    }
    if (control.rightDown) {
        request.set_right_button_down(*control.rightDown);
    }
    if (control.keys) {
        request.set_keyboard_value(*control.keys);
    }
    if (control.middleDown) {
        request.set_mid_button_down(*control.middleDown);
    }
    return detail::serializeRequest(request, keyboardMouseContract);
}

KeyboardMouseDecodeResult decodeKeyboardMouseControl(const QByteArray &payload)
{
    using Request = wire::KeyboardMouseControl;
    Request request;
    const auto error = detail::parseRequest(payload, request,
        Request::kMouseXFieldNumber, Request::kMidButtonDownFieldNumber);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }

    domain::KeyboardMouseControl control;
    control.mouseX = detail::readScalar(request.has_mouse_x(), request.mouse_x());
    control.mouseY = detail::readScalar(request.has_mouse_y(), request.mouse_y());
    control.wheel = detail::readScalar(request.has_mouse_z(), request.mouse_z());
    control.leftDown = detail::readScalar(request.has_left_button_down(), request.left_button_down());
    control.rightDown = detail::readScalar(request.has_right_button_down(), request.right_button_down());
    control.keys = detail::readScalar(request.has_keyboard_value(), request.keyboard_value());
    control.middleDown = detail::readScalar(request.has_mid_button_down(), request.mid_button_down());
    return {control, {}};
}

} // namespace rm27::protocol
