#pragma once

#include "video/HevcFileDecoder.h"

class QProcess;

namespace rm27::video::detail {

// 解码线程内同步运行。提供 pumpInput 时从标准输入读 Annex B，否则使用 file。
// 回调只在本次调用期间有效。返回帧数、停止原因和 FFmpeg 末段诊断。
HevcDecodeResult decodeHevc(const QString &file, const std::atomic_bool &stopRequested,
                            const HevcFileDecoder::FrameHandler &onFrame,
                            const std::function<void(QProcess &)> &pumpInput = {},
                            const std::function<void(const QString &)> &onDiagnostic = {});

} // namespace rm27::video::detail
