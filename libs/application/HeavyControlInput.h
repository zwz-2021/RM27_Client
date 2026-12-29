#pragma once

#include <QByteArray>

#include <functional>
#include <memory>
#include <optional>

namespace rm27::application {

class ClientSession;
class ControllerRelay;
class HeavyControlScheduler;
class HeavyControlWriteClock;

// 仅会话线程访问。异步采集先在该线程取凭据，完成时带原凭据回到该线程提交。
class HeavyControlInput final {
public:
    ~HeavyControlInput();

    class Ticket {
        friend class HeavyControlInput;
        Ticket() = default;

        // 独立对象标识每次采集。即使新会话复用了旧地址，也不能接收旧凭据。
        struct Marker {};
        std::shared_ptr<const Marker> marker_ = std::make_shared<Marker>();
    };

    // 焦点通知到达前可能已有槽函数运行。各入口用实时查询再确认，失焦、禁用或源离线立即清空。
    void setFocusProbe(std::function<bool()> hasFocus);
    void setFocused(bool focused);
    void setEnabled(bool enabled);
    void setSourceAvailable(bool available);

    // 前提不足返回空。只接受最近一次采集的首次交付，超长则拒绝并清空旧值。
    std::optional<Ticket> beginSample();
    bool submit(const Ticket &ticket, const QByteArray &bytes);

    // 更换接收端使旧凭据与待发数据失效。有接收端时仅调度器取样，同步交给接收端。
    void setReceiver(std::function<void(QByteArray)> receiver,
                     std::shared_ptr<const HeavyControlWriteClock> writes = {});

    // 未绑定接收端时取走一份自有字节。没有样本返回空可选值，显式空字节仍是一份样本。
    std::optional<QByteArray> take();

private:
    friend class ClientSession;
    friend class ControllerRelay;
    explicit HeavyControlInput(const ClientSession &session);
    HeavyControlInput(const HeavyControlInput &) = delete;
    HeavyControlInput &operator=(const HeavyControlInput &) = delete;

    // 控制器独占从操作手确认到下一次输入失效之间的时段。失效后需要重新确认。
    bool enableController(std::function<bool()> live);
    void discardSample();
    void clear();
    void updateCondition(bool &condition, bool satisfied);
    bool revalidate();
    std::optional<QByteArray> takePending();

    const ClientSession &session_;
    std::function<bool()> focusProbe_;
    std::function<bool()> controllerLive_;
    bool focused_ = false;
    bool enabled_ = false;
    bool available_ = false;
    quint64 generation_ = 0;
    std::optional<Ticket> collecting_;
    std::optional<QByteArray> pending_;
    std::unique_ptr<HeavyControlScheduler> scheduler_;
};

} // namespace rm27::application
