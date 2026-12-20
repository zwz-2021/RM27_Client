#pragma once

#include "domain/BasicData.h"
#include "domain/CustomControl.h"
#include "domain/MapClickCmd.h"

#include <QByteArray>
#include <QString>
#include <cstdint>
#include <optional>

namespace rm27::protocol {

struct TopicContract {
    const char *name;
    int frequencyHz; // Zero denotes a triggered event with no periodic deadline.
    int maximumQos;
};

const TopicContract *contractFor(const QString &topic);

struct DecodeResult {
    std::optional<domain::BasicMessage> message;
    QString error;
};

struct EncodeResult {
    QString topic;
    QByteArray payload;
    QString error;
};

// No network connection or state merging. Empty optional messages stay empty.
DecodeResult decode(const QString &topic, const QByteArray &payload);
EncodeResult encode(const domain::BasicMessage &message);

// §2.2.2. Offline wire contract only. Absence is distinct from an explicit empty block.
inline constexpr TopicContract customControlContract{"CustomControl", 75, 1};
inline constexpr qsizetype customControlMaxDataBytes = domain::customControlMaxDataBytes;

struct CustomControlDecodeResult {
    std::optional<QByteArray> data;
    QString error;
};

EncodeResult encodeCustomControl(const std::optional<QByteArray> &data);
CustomControlDecodeResult decodeCustomControl(const QByteArray &payload);

// §2.2.18. Offline wire layout only. Seat policy and click intervals are separate.
inline constexpr TopicContract mapClickCmdContract{"MapClickCmd", 0, 1};

struct MapClickCmdDecodeResult {
    std::optional<domain::MapClickCmd> command;
    QString error;
};

EncodeResult encodeMapClickCmd(const domain::MapClickCmd &command);
MapClickCmdDecodeResult decodeMapClickCmd(const QByteArray &payload);

// Triggered uplink, 10 Hz maximum. Kept out of the downlink contract table.
inline constexpr TopicContract runeActivateCommandContract{"RuneActivateCommand", 10, 1};

struct RuneActivateDecodeResult {
    std::optional<std::uint32_t> activate; // Raw field, including explicit zero and unknown codes.
    QString error; // Empty on a valid payload, even when the field is absent.
};

// Offline only. There is just one defined request and no implied permission or outcome.
EncodeResult encodeRuneActivateCommand();
RuneActivateDecodeResult decodeRuneActivateCommand(const QByteArray &payload);

} // namespace rm27::protocol
