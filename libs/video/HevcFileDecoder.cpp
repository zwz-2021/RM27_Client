#include "video/HevcFileDecoder.h"
#include "video/HevcDecodeProcess.h"

#include <utility>

namespace rm27::video {

HevcFileDecoder::~HevcFileDecoder()
{
    requestStop();
    waitForFinished();
}

bool HevcFileDecoder::start(const QString &file, FrameHandler onFrame)
{
    if (worker_ || !onFrame) {
        return false;
    }
    stopRequested_ = false;
    result_ = {};
    worker_.reset(QThread::create([this, file, onFrame = std::move(onFrame)] {
        result_ = detail::decodeHevc(file, stopRequested_, onFrame);
    }));
    worker_->start();
    return true;
}

void HevcFileDecoder::requestStop()
{
    stopRequested_ = true;
}

HevcDecodeResult HevcFileDecoder::waitForFinished()
{
    if (worker_) {
        worker_->wait();
        worker_.reset();
    }
    return result_;
}

} // namespace rm27::video
