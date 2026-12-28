#include "ClientSession.h"

#include <algorithm>

namespace rm27::application {
namespace {

QString parameterPreview(const domain::EventData &event)
{
    if (!event.param) {
        return QStringLiteral("未提供");
    }

    // 只限制提示的字节数，原串已留在会话。截断点落在 UTF-8 续字节时退回字符起点。
    constexpr std::size_t previewLimitBytes = 96;
    const auto &raw = *event.param;
    auto previewBytes = std::min(raw.size(), previewLimitBytes);
    if (previewBytes == raw.size()) {
        return QString::fromUtf8(raw.data(), static_cast<qsizetype>(previewBytes));
    }
    while (previewBytes > 0 && (static_cast<unsigned char>(raw[previewBytes]) & 0xc0u) == 0x80u) {
        --previewBytes;
    }
    return QString::fromUtf8(raw.data(), static_cast<qsizetype>(previewBytes))
        + QStringLiteral("…（共 %1 字节）").arg(raw.size());
}

} // namespace

void ClientSession::acceptEvent(const domain::EventData &event, qint64 receivedAtMs)
{
    if (basicState_.recordEvent(event, receivedAtMs)) {
        // §2.2.7 事件 14 只说明进入缓冲。事件 15 不带请求号、难度或判定时刻。
        // 开始请求仍观察核心运动，不能用一次无归属的旧结果解除选档等待。
        if (event.kind() == domain::EventKind::AssemblyResult && lastAssembly_
            && lastAssembly_->action != domain::AssemblyAction::Start) {
            markResultUnknown(domain::Operation::Assembly, receivedAtMs,
                              QStringLiteral("已收到无编号装配结果，无法归属，本次结果未知。"));
        }
        clearEventDiagnostic();
        return;
    }
    const auto id = event.event_id ? QString::number(*event.event_id) : QStringLiteral("未提供");
    const auto reason = event.kind() ? QStringLiteral("当前工作台尚未展示") : QStringLiteral("未知编号");
    setDiagnostic(QStringLiteral("Event %1（%2），参数：%3").arg(id, reason, parameterPreview(event)));
}

void ClientSession::clearEventDiagnostic()
{
    if (diagnostic_.startsWith(QStringLiteral("Event "))
        || diagnostic_.startsWith(QStringLiteral("已丢弃 Event 坏包"))) {
        setDiagnostic({});
    }
}

} // namespace rm27::application
