#include "ClientSession.h"

#include "SampleFreshness.h"

namespace rm27::application {
namespace {

// 未提供与显式空串必须分开，否则工作台会漏掉从“无字段”变为 0 字节的通知。
std::optional<std::size_t> contentBytes(const domain::CustomByteBlock &block)
{
    if (!block.data) {
        return std::nullopt;
    }
    return block.data->size();
}

} // namespace

void ClientSession::acceptByteBlock(const domain::CustomByteBlock &block, const Reception &reception)
{
    // §2.2.20 只限制 data 字段，直接交付的类型化样本也要校验。载荷不按视频或文本猜解。
    const bool oversized = block.data && block.data->size() > domain::CustomByteBlock::maxDataBytes;
    bool changed = reception.readingsChanged;
    if (reception.identityReady && domain::isOperatorSeat(seat_, robotId_) && !oversized) {
        auto &sample = basicState_.customByteBlock;
        const bool stale = reception.expired(fastSampleMs);
        // 50 Hz 每次替换原始内容。只在可见时效或长度变化时刷新整页。
        changed |= !sample.value || sample.stale != stale
            || (!stale && contentBytes(*sample.value) != contentBytes(block));
        sample = {block, stale, reception.receivedAtMs};
    }
    if (changed && reception.generation == dataGeneration_) {
        emit basicStateChanged();
    }
}

} // namespace rm27::application
