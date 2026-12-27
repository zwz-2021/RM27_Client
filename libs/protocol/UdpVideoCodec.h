#pragma once

#include "video/UdpVideoStatus.h"
#include <QByteArrayView>
#include <QtEndian>
#include <optional>

namespace rm27::protocol {

// 通信第 2 章。整包不在 8～1400 字节以内时返回空。包头按值返回，不持有收包缓冲。
// 对能够识别帧号的包保留原字段，净载荷矛盾由收包诊断和组帧器共同处理。
inline std::optional<video::UdpVideoHeader> decodeVideoHeader(QByteArrayView datagram)
{
    if (datagram.size() < video::VideoHeaderBytes || datagram.size() > video::MaxVideoDatagramBytes) {
        return std::nullopt;
    }

    const char *bytes = datagram.data();
    return video::UdpVideoHeader{
        qFromBigEndian<quint16>(bytes),
        qFromBigEndian<quint16>(bytes + 2),
        qFromBigEndian<quint32>(bytes + 4)
    };
}

} // namespace rm27::protocol
