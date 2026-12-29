#include "ClientSession.h"

#include "domain/MapClickContent.h"
#include "domain/MapClickRecipients.h"
#include "protocol/BasicCodec.h"

#include <algorithm>
#include <tuple>
#include <utility>

namespace rm27::application {
namespace {

QString recipientError(domain::MapClickRecipientIssue issue)
{
    using Issue = domain::MapClickRecipientIssue;
    switch (issue) {
    case Issue::EmptySelection: return QStringLiteral("请填写己方接收编号。");
    case Issue::TooMany: return QStringLiteral("最多指定 %1 个接收编号。").arg(domain::mapClickRecipientBytes);
    case Issue::OtherTeam: return QStringLiteral("接收列表中有对方编号，请改用己方编号。");
    case Issue::ReservedId: return QStringLiteral("接收列表中有保留编号。");
    default: return QStringLiteral("接收列表中有无法识别的编号。");
    }
}

QString targetError(domain::MapClickTargetIssue issue)
{
    using Issue = domain::MapClickTargetIssue;
    switch (issue) {
    case Issue::OutsideField: return QStringLiteral("坐标超出场地范围。");
    case Issue::MissingCoordinate:
    case Issue::NonFiniteCoordinate: return QStringLiteral("请填写有效的 X 和 Y 米值。");
    case Issue::OwnTeam: return QStringLiteral("目标为己方，请填写对方编号。");
    case Issue::UnknownOpponent:
    case Issue::MissingOpponent:
    case Issue::ReservedOpponent: return QStringLiteral("请填写有效的对方编号。");
    default: return QStringLiteral("请选择标记目标。");
    }
}

QString fillRecipients(domain::MapClickCmd &draft, domain::Team team,
                       const std::vector<std::uint32_t> &recipients)
{
    // 广播不能携带上次指定的列表。正式端对广播空字段的要求尚待确认。
    draft.robot_id.reset();
    switch (domain::mapClickScope(draft.is_send_all)) {
    case domain::MarkerScope::Missing:
    case domain::MarkerScope::Unknown: return QStringLiteral("请选择标记范围。");
    case domain::MarkerScope::WithSentry:
    case domain::MarkerScope::WithoutSentry: return {};
    case domain::MarkerScope::Designated: break;
    }

    auto list = domain::makeMapClickRecipients(team, recipients);
    if (const auto *issue = std::get_if<domain::MapClickRecipientIssue>(&list)) {
        return recipientError(*issue);
    }
    draft.robot_id = std::get<std::string>(std::move(list));
    return {};
}

// 草稿可以保留诊断编号。实际发送仅采用本赛季地面机器人，场地设施和重复投递没有依据。
bool fieldRobot(std::uint32_t id)
{
    const auto identity = domain::identifyRobot(id);
    const auto &numbers = domain::fieldRobotNumbers;
    return identity && std::find(numbers.begin(), numbers.end(), identity->teamNumber()) != numbers.end();
}

// §2.2.17–18 字段同序。保留省略与显式零的区别，不按屏幕四舍五入后的坐标比对。
template<class Mark>
auto markFields(const Mark &mark)
{
    return std::tie(mark.is_send_all, mark.robot_id, mark.mode, mark.enemy_id, mark.ascii,
                    mark.type, mark.map_x, mark.map_y);
}

} // namespace

QString ClientSession::prepareMapClick(domain::MapClickCmd &mark)
{
    if (mark.robot_id) {
        std::string seen;
        for (const unsigned char id : *mark.robot_id) {
            if (id == 0) {
                break;
            }
            if (!fieldRobot(id) || seen.find(static_cast<char>(id)) != std::string::npos) {
                return QStringLiteral("请指定不重复的己方地面机器人编号。");
            }
            seen.push_back(static_cast<char>(id));
        }
    }
    // §2.2.18 只填写当前选择的可选项，不把上次的图标或另一种目标一起发送。
    if (domain::mapClickKind(mark.mode) != domain::MarkerKind::Custom) {
        mark.ascii.reset();
    }
    if (domain::mapClickMode(mark.type) == domain::MarkerMode::Map) {
        mark.enemy_id.reset();
    } else {
        if (!mark.enemy_id || !fieldRobot(*mark.enemy_id)) {
            return QStringLiteral("请指定对方地面机器人编号。");
        }
        mark.map_x.reset();
        mark.map_y.reset();
    }
    return {};
}

QString ClientSession::mapClickPrerequisiteError(quint64 generation) const
{
    return commandPrerequisiteError(domain::Operation::MapClick, generation);
}

ClientSession::MapDraft ClientSession::checkMapDraft(
    quint64 generation, domain::MapClickCmd draft, const std::vector<std::uint32_t> &recipients) const
{
    if (!domain::isCommanderSeat(seat_, robotId_)) {
        return QStringLiteral("仅指挥席可核对标记草稿。");
    }
    const auto reason = businessActionPrerequisiteError();
    if (!reason.isEmpty()) {
        return reason;
    }
    if (generation == 0 || generation != draftGeneration_) {
        return QStringLiteral("原输入已失效，请重新填写。");
    }

    const auto team = domain::identifyRobot(robotId_)->team;
    const auto listError = fillRecipients(draft, team, recipients);
    if (!listError.isEmpty()) {
        return listError;
    }
    if (const auto issue = domain::mapClickStyleProblem(draft)) {
        using Issue = domain::MapClickStyleIssue;
        if (*issue == Issue::MissingIcon || *issue == Issue::InvalidIcon) {
            return QStringLiteral("图标限单个大写字母 C–L、N、O 或 Q–Z。");
        }
        return QStringLiteral("请选择标记类型。");
    }
    if (const auto issue = domain::mapClickTargetProblem(draft, team)) {
        return targetError(*issue);
    }
    return draft;
}

QString ClientSession::sendMapClick(quint64 generation, domain::MapClickCmd draft,
                                    const std::vector<std::uint32_t> &recipients)
{
    constexpr auto action = domain::Operation::MapClick;
    if (const auto error = mapClickPrerequisiteError(generation); !error.isEmpty()) {
        return error;
    }
    auto checked = checkMapDraft(generation, std::move(draft), recipients);
    if (const auto *error = std::get_if<QString>(&checked)) {
        return *error;
    }
    auto &mark = std::get<domain::MapClickCmd>(checked);
    if (const auto error = prepareMapClick(mark); !error.isEmpty()) {
        return error;
    }

    // §1.3.1 大地图指挥标记。只计实际交接，不让修改草稿消耗间隔。
    using Clock = MapClickInterval::Clock;
    if (mapClickInterval_.tryStart(Clock::now()) != MapClickTiming::Started) {
        return QStringLiteral("上一条标记仍在传输或间隔不足 0.5 秒，请稍后重新确认。");
    }
    const auto error = submitCommand(action, protocol::encodeMapClickCmd(mark));
    if (!error.isEmpty()) {
        finishMapClickInterval();
        return error;
    }
    lastMapClick_ = std::move(mark);
    return {};
}

std::optional<domain::MapClickCmd> ClientSession::lastMapClickRequest() const
{
    return confirmedReadTimeMs() ? lastMapClick_ : std::nullopt;
}

void ClientSession::observeMapClick(const domain::MapClickInfo &report, qint64 receivedAtMs)
{
    if (lastMapClick_ && markFields(report) == markFields(*lastMapClick_)) {
        observeCommand(domain::Operation::MapClick, receivedAtMs,
                       QStringLiteral("收到同内容标记，来源和队友是否已读未知。"));
    }
}

void ClientSession::finishMapClickInterval()
{
    if (!mapClickInterval_.finish(MapClickInterval::Clock::now())) {
        // 计时回退时保留占用。等清理当前批次后再报告，避免同步槽切换连接。
        QMetaObject::invokeMethod(this, [this] {
            setDiagnostic(QStringLiteral("标记交接计时异常，后续发送已受限，请检查系统时钟。"));
        }, Qt::QueuedConnection);
    }
}

} // namespace rm27::application
