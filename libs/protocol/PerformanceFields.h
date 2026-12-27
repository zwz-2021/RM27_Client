#pragma once

namespace rm27::protocol::detail {

// 性能请求与同步共用字段定义。存在性独立于取值，不能用零补缺失项。
template<class Target, class Source>
Target performanceFields(const Source &source)
{
    Target result;
    if (source.has_shooter()) {
        result.shooter = source.shooter();
    }
    if (source.has_chassis()) {
        result.chassis = source.chassis();
    }
    if (source.has_sentry_control()) {
        result.sentry_control = source.sentry_control();
    }
    return result;
}

template<class Target, class Source>
Target performanceWire(const Source &source)
{
    Target result;
    if (source.shooter) {
        result.set_shooter(*source.shooter);
    }
    if (source.chassis) {
        result.set_chassis(*source.chassis);
    }
    if (source.sentry_control) {
        result.set_sentry_control(*source.sentry_control);
    }
    return result;
}

} // namespace rm27::protocol::detail
