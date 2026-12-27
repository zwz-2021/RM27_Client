#include "BasicCodec.h"

#include "PerformanceFields.h"
#include "WireValidation.h"
#include "domain/SentryIntervention.h"
#include "rm27_base.pb.h"

#include <cmath>
#include <string>
#include <utility>

namespace rm27::protocol {
namespace {

// 只负责命令与载荷转换。空载荷可能表示所有字段缺失，用 error 判断失败。
template<class Request>
EncodeResult serializeRequest(const Request &request, const TopicContract &contract)
{
    const auto topic = QString::fromLatin1(contract.name);
    std::string bytes;
    if (!request.SerializeToString(&bytes)) {
        return {{}, {}, QStringLiteral("%1 Protobuf 编码失败。").arg(topic)};
    }
    return {topic, QByteArray::fromStdString(bytes), {}};
}

template<class Request>
QString parseRequest(const QByteArray &payload, Request &request, int firstField, int lastField)
{
    if (payload.size() > detail::maxLocalPayloadBytes) {
        return QStringLiteral("负载超过本地 1 MiB 防护上限。");
    }
    const auto &descriptor = *Request::descriptor();
    const auto error = detail::validateWireFields(payload, descriptor, firstField, lastField);
    if (!error.isEmpty()) {
        return error;
    }
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size()))) {
        return QStringLiteral("%1 Protobuf 负载不完整或格式错误。").arg(QString::fromStdString(descriptor.name()));
    }
    return {};
}

} // namespace

EncodeResult encodeCustomControl(const std::optional<QByteArray> &data)
{
    wire::CustomControl request;
    if (data) {
        if (data->size() > customControlMaxDataBytes) {
            return {{}, {}, detail::customControlLengthError()};
        }
        request.set_data(data->constData(), static_cast<std::size_t>(data->size()));
    }
    return serializeRequest(request, customControlContract);
}

CustomControlDecodeResult decodeCustomControl(const QByteArray &payload)
{
    using Request = wire::CustomControl;
    Request request;
    const auto error = parseRequest(payload, request,
                                    Request::kDataFieldNumber, Request::kDataFieldNumber);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    if (!request.has_data()) {
        return {std::nullopt, {}};
    }
    return {QByteArray::fromStdString(request.data()), {}};
}

EncodeResult encodeMapClickCmd(const domain::MapClickCmd &command)
{
    if (command.robot_id && command.robot_id->size() != domain::MapClickCmd::recipientBytes) {
        return {{}, {}, detail::mapClickCmdLengthError()};
    }
    if ((command.map_x && !std::isfinite(*command.map_x))
        || (command.map_y && !std::isfinite(*command.map_y))) {
        return {{}, {}, QStringLiteral("MapClickCmd 的地图坐标必须为有限数值。")};
    }

    wire::MapClickCmd request;
    if (command.is_send_all) {
        request.set_is_send_all(*command.is_send_all);
    }
    if (command.robot_id) {
        request.set_robot_id(*command.robot_id);
    }
    if (command.mode) {
        request.set_mode(*command.mode);
    }
    if (command.enemy_id) {
        request.set_enemy_id(*command.enemy_id);
    }
    if (command.ascii) {
        request.set_ascii(*command.ascii);
    }
    if (command.type) {
        request.set_type(*command.type);
    }
    if (command.map_x) {
        request.set_map_x(*command.map_x);
    }
    if (command.map_y) {
        request.set_map_y(*command.map_y);
    }
    return serializeRequest(request, mapClickCmdContract);
}

MapClickCmdDecodeResult decodeMapClickCmd(const QByteArray &payload)
{
    using Request = wire::MapClickCmd;
    Request request;
    const auto error = parseRequest(payload, request,
                                    Request::kIsSendAllFieldNumber, Request::kMapYFieldNumber);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    domain::MapClickCmd command;
    if (request.has_is_send_all()) {
        command.is_send_all = request.is_send_all();
    }
    if (request.has_robot_id()) {
        command.robot_id = request.robot_id();
    }
    if (request.has_mode()) {
        command.mode = request.mode();
    }
    if (request.has_enemy_id()) {
        command.enemy_id = request.enemy_id();
    }
    if (request.has_ascii()) {
        command.ascii = request.ascii();
    }
    if (request.has_type()) {
        command.type = request.type();
    }
    if (request.has_map_x()) {
        command.map_x = request.map_x();
    }
    if (request.has_map_y()) {
        command.map_y = request.map_y();
    }
    return {std::move(command), {}};
}

EncodeResult encodeRuneActivateCommand()
{
    wire::RuneActivateCommand request;
    // §2.2.26 仅发送激活请求，结果由下行状态确认。
    constexpr std::uint32_t activate = 1;
    request.set_activate(activate);
    return serializeRequest(request, runeActivateCommandContract);
}

RuneActivateDecodeResult decodeRuneActivateCommand(const QByteArray &payload)
{
    using Request = wire::RuneActivateCommand;
    Request request;
    const auto error = parseRequest(payload, request,
                                    Request::kActivateFieldNumber, Request::kActivateFieldNumber);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    if (!request.has_activate()) {
        return {std::nullopt, {}};
    }
    return {request.activate(), {}};
}

EncodeResult encodeAssemblyCommand(const domain::AssemblyCommand &command)
{
    wire::AssemblyCommand request;
    if (command.operation) {
        request.set_operation(*command.operation);
    }
    if (command.difficulty) {
        request.set_difficulty(*command.difficulty);
    }
    return serializeRequest(request, assemblyCommandContract);
}

AssemblyCommandDecodeResult decodeAssemblyCommand(const QString &topic, const QByteArray &payload)
{
    if (topic != QLatin1String(assemblyCommandContract.name)) {
        return {std::nullopt, QStringLiteral("装配请求主题应为 AssemblyCommand。")};
    }
    using Request = wire::AssemblyCommand;
    Request request;
    const auto error = parseRequest(payload, request,
                                    Request::kOperationFieldNumber, Request::kDifficultyFieldNumber);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    domain::AssemblyCommand command;
    if (request.has_operation()) {
        command.operation = request.operation();
    }
    if (request.has_difficulty()) {
        command.difficulty = request.difficulty();
    }
    return {command, {}};
}

EncodeResult encodePerformanceCommand(const domain::RobotPerformanceSelectionCommand &command)
{
    const auto request = detail::performanceWire<wire::RobotPerformanceSelectionCommand>(command);
    return serializeRequest(request, performanceCommandContract);
}

PerformanceCommandDecodeResult decodePerformanceCommand(const QByteArray &payload)
{
    using Request = wire::RobotPerformanceSelectionCommand;
    Request request;
    const auto error = parseRequest(payload, request,
                                    Request::kShooterFieldNumber, Request::kSentryControlFieldNumber);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    return {detail::performanceFields<domain::RobotPerformanceSelectionCommand>(request), {}};
}

EncodeResult encodeDartCommand(const domain::DartCommand &command)
{
    wire::DartCommand request;
    if (command.target_id) {
        request.set_target_id(*command.target_id);
    }
    if (command.open) {
        request.set_open(*command.open);
    }
    if (command.launch_confirm) {
        request.set_launch_confirm(*command.launch_confirm);
    }
    return serializeRequest(request, dartCommandContract);
}

DartCommandDecodeResult decodeDartCommand(const QByteArray &payload)
{
    using Request = wire::DartCommand;
    Request request;
    const auto error = parseRequest(payload, request,
                                    Request::kTargetIdFieldNumber, Request::kLaunchConfirmFieldNumber);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    domain::DartCommand command;
    if (request.has_target_id()) {
        command.target_id = request.target_id();
    }
    if (request.has_open()) {
        command.open = request.open();
    }
    if (request.has_launch_confirm()) {
        command.launch_confirm = request.launch_confirm();
    }
    return {command, {}};
}

EncodeResult encodeSentryCtrlCommand(std::int64_t commandId)
{
    if (!domain::validSentryCommand(commandId)) {
        return {{}, {}, QStringLiteral("SentryCtrlCommand 指令编号应为 1 或 3 到 12。")};
    }
    wire::SentryCtrlCommand request;
    request.set_command_id(static_cast<std::uint32_t>(commandId));
    return serializeRequest(request, sentryCtrlCommandContract);
}

SentryCtrlCommandDecodeResult decodeSentryCtrlCommand(const QByteArray &payload)
{
    using Request = wire::SentryCtrlCommand;
    Request request;
    const auto error = parseRequest(payload, request,
                                    Request::kCommandIdFieldNumber, Request::kCommandIdFieldNumber);
    if (!error.isEmpty()) {
        return {std::nullopt, error};
    }
    if (!request.has_command_id()) {
        return {std::nullopt, {}};
    }
    return {request.command_id(), {}};
}

} // namespace rm27::protocol
