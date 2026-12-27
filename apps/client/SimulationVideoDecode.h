#pragma once

#include "VideoPlayback.h"

namespace rm27::client {

// 兼容使用旧类型名的联调工具。正式与模拟连接共用 VideoPlayback。
using SimulationVideoDecode = VideoPlayback;

} // namespace rm27::client
