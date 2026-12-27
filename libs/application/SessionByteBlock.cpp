#include "ClientSession.h"

#include "SampleFreshness.h"

namespace rm27::application {

void ClientSession::acceptByteBlock(const domain::CustomByteBlock &block, const Reception &reception)
{
    // §2.2.20 只限制 data 字段，直接交付的类型化样本也要校验。载荷不按视频或文本猜解。
    const bool oversized = block.data && block.data->size() > domain::CustomByteBlock::maxDataBytes;
    if (reception.identityReady && oversized) {
        setDiagnostic(QStringLiteral("CustomByteBlock 超出 %1 字节，已忽略。")
                          .arg(domain::CustomByteBlock::maxDataBytes));
        notifySampleChanges(reception.generation, reception.readingsChanged);
        return;
    }
    if (reception.identityReady) {
        basicState_.customByteBlock = {block, reception.expired(fastSampleMs), reception.receivedAtMs};
    }

    // 50 Hz 的原始数据单独通知。先处理其他读数的过期，期间若已换连接就不再发送旧通知。
    if (reception.readingsChanged) {
        emit basicStateChanged();
    }
    notifySampleChanges(reception.generation, false, reception.identityReady);
}

} // namespace rm27::application
