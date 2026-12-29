import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

Rectangle {
  id: root
  required property ClientViewModel viewModel
  required property bool detailsOpen
  required property QtObject indicators
  property QtObject controller: null
  property bool overlay: false
  readonly property var session: viewModel.sessionReading
  readonly property var game: viewModel.gameReading
  readonly property bool preparation: game.phase === "preparation"
  readonly property bool showChecks: !viewModel.preview && session.active === true
                                     && (!game.received || game.phase === "waiting" || preparation)
  readonly property bool compact: width < 880 || (showChecks && width < 1030)
  readonly property bool restricted: viewModel.infantrySeat
                                     || !viewModel.operationPermissions.some(row => row.configured && row.protocolReady)
  readonly property bool identityAlarm: session.identity === "mismatch" || session.identity === "missing_id"
                                        || session.identity === "stale" || !!session.typeMismatch
  readonly property string team: session.team === "blue" ? "蓝方" : "红方"
  signal showChecksRequested()
  signal toggleDetails()
  signal showController()

  function preparationHint() {
    if (!session.identityReady || !preparation)
      return ""
    if (viewModel.infantrySeat) {
      const sample = viewModel.performanceReading
      if (!sample.available)
        return "性能 " + (sample.freshness ?? "等待同步")
      return "底盘 " + (sample.chassis ?? "—") + "　发射 " + (sample.shooter ?? "—")
    }
    return viewModel.commanderSeat ? "自检前核对哨兵方式" : "F6　查看本机许可"
  }

  function identityText() {
    if (session.connection === "disconnected")
      return "已停止 · 无实收身份"
    switch (session.identity) {
    case "matched":
      return "实收 " + session.reportedRobotId + (session.typeMismatch ? " · 类型不符" : " · 已匹配")
    case "mismatch": return "身份不符 · 收到 " + session.reportedRobotId
    case "missing_id": return "实收缺少编号"
    case "stale": return "实收身份已过期"
    default: return "等待实收身份"
    }
  }

  implicitHeight: compact ? 68 : 40
  gradient: Gradient {
    GradientStop { position: 0; color: root.overlay ? "#12000000" : "#21272a" }
    GradientStop { position: 0.5; color: root.overlay ? "#88000000" : "#171b1d" }
    GradientStop { position: 1; color: root.overlay ? "#c4000000" : "#101314" }
  }

  component Status: Label {
    Accessible.id: objectName
    color: Theme.white
    font.family: Theme.bodyFont
    font.pixelSize: 14
    font.bold: true
    style: Text.Raised
    styleColor: "#db000000"
    textFormat: Text.PlainText
  }

  component BarAction: Button {
    id: barButton
    property color labelColor: Theme.white
    Accessible.id: objectName
    hoverEnabled: true
    implicitHeight: 36
    implicitWidth: implicitContentWidth + 20
    padding: 0
    contentItem: Status {
      text: barButton.text
      color: barButton.hovered ? Theme.aqua : barButton.labelColor
      verticalAlignment: Text.AlignVCenter
      horizontalAlignment: Text.AlignHCenter
    }
    background: Rectangle {
      color: barButton.down ? "#805e9197" : barButton.hovered ? "#5941858d" : "transparent"
      border.width: barButton.visualFocus ? 2 : 0
      border.color: Theme.aqua
      radius: 2
    }
  }

  RowLayout {
    anchors.fill: parent
    anchors.leftMargin: root.compact ? 12 : 28
    anchors.rightMargin: root.compact ? 6 : 20
    spacing: 8
    GridLayout {
      columns: root.compact ? 1 : 2
      rowSpacing: 4
      columnSpacing: 14
      RowLayout {
        spacing: root.compact ? 8 : 14
        Status {
          objectName: "modeLabel"
          Accessible.name: root.viewModel.modeText
          text: root.session.mode === "simulation" ? "模拟" : root.session.mode === "official" ? "正式"
                : root.viewModel.preview ? "预览" : "配置错误"
          color: "#b2feff"
        }
        Status {
          objectName: "sessionTarget"
          visible: !!root.session.target
          Accessible.name: root.team + " · " + root.session.target + " · 编号 " + root.session.configuredRobotId
          text: root.team + " · " + (root.session.target || "")
        }
        Status {
          objectName: "seatLabel"
          visible: !!root.session.target
          Accessible.name: root.viewModel.seatText
          text: (root.viewModel.infantrySeat ? "步兵席" : root.viewModel.heavySeat ? "重装席" : "指挥席")
                + " · " + (root.session.configuredRobotId || "—")
        }
        Status {
          objectName: "sessionReadOnly"
          visible: !!root.session.target && root.restricted
          text: "只读"
          color: "#a4f9ff"
          leftPadding: 6
          rightPadding: 6
          topPadding: 1
          bottomPadding: 1
          background: Rectangle { color: "#8a01282f"; border.color: "#b58ee1e5" }
        }
      }

      Status {
        objectName: "sessionIdentity"
        text: root.viewModel.preview ? root.viewModel.modeText : root.identityText()
        color: root.identityAlarm ? Theme.amber : "#e0e8eb"
        font.bold: root.identityAlarm
      }
    }
    // 赛前核对只借用身份栏的空位，不给图传叠加常驻面板。
    Item {
      id: slot
      Layout.fillWidth: true
      Layout.fillHeight: true
      Layout.minimumWidth: 0
      GridLayout {
        anchors.centerIn: parent
        visible: root.showChecks && !root.detailsOpen && slot.width >= checklist.implicitWidth
        columns: root.compact ? 1 : 2
        rowSpacing: 0
        columnSpacing: 9
        Status {
          id: preflight
          objectName: "preparationReadings"
          Layout.alignment: Qt.AlignHCenter
          readonly property string hint: root.preparationHint()
          readonly property real available: slot.width - (root.compact ? 0 : checklist.implicitWidth + 10)
          readonly property string countText: "订阅 " + root.indicators.subscriptionText
          readonly property string fullText: countText + (hint ? "　·　" + hint : "")
          FontMetrics { id: metrics; font: preflight.font }
          visible: available >= metrics.advanceWidth(countText) + 2
          text: available >= metrics.advanceWidth(fullText) + 2 ? fullText : countText
          font.pixelSize: 14
          color: root.indicators.online && root.indicators.subscribed === root.indicators.topics.length
                 ? Theme.white : Theme.amber
        }
        BarAction {
          id: checklist
          objectName: "preparationChecks"
          Layout.alignment: Qt.AlignHCenter
          text: "接收自检"
          labelColor: Theme.aqua
          onClicked: root.showChecksRequested()
        }
      }
    }
    Status {
      objectName: "lastPenalty"
      visible: root.session.identityReady === true && root.viewModel.penaltyReading.received === true
               && (!root.compact || root.width >= 745)
      text: "最近判罚 · " + root.viewModel.penaltyStatusText
      color: Theme.amber
      font.pixelSize: 13
      Layout.minimumWidth: 0
      elide: Text.ElideRight
      Accessible.description: root.viewModel.penaltySummary + " · 对象未知"
      ToolTip.visible: hover.hovered
      ToolTip.text: Accessible.description
      HoverHandler { id: hover }
    }
    BarAction {
      objectName: "controllerDetails"
      visible: root.controller !== null && root.viewModel.heavySeat
      readonly property bool sending: !!root.controller?.forwarding
      readonly property bool receiving: !!root.controller?.validFrame
      text: sending ? "控制器 · 转发中" : receiving ? "控制器 · 只读"
                    : root.controller?.online ? "控制器 · 等待帧" : "控制器"
      labelColor: sending ? Theme.aqua : receiving ? Theme.white : Theme.amber
      onClicked: root.showController()
    }
    BarAction {
      objectName: "sessionDetails"
      text: root.detailsOpen ? "P　返回" : root.viewModel.preview ? "P　运行诊断" : "P　设置"
      onClicked: root.toggleDetails()
    }
    BarAction {
      objectName: "disconnectAndReselect"
      visible: !root.viewModel.preview
      text: "断开并重选"
      onClicked: root.viewModel.disconnectAndReselect()
    }
  }
}
