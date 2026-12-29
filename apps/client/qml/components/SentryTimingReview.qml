import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

// 同步仅提供姿态、强化和弱化。三项现场计时互相独立，留空始终表示未知。
ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property var operation
  required property string accessError
  readonly property var reading: viewModel.sentryReading
  readonly property string observed: [reading.posture, reading.powered, reading.weakened].join("|")
  readonly property var timing: operation.posture
                                ? viewModel.reviewSentryTiming(operation.id, posture.text, powered.text, sinceSwitch.text)
                                : ({})
  readonly property string warning: accessError
    || (reading.localPostureCooldown ? "距本机上次请求不足 " + reading.cooldownSeconds + " 秒。" : "")
    || timing.error || ""
  property var confirmed: null

  function reset() {
    confirmed = null
    posture.clear()
    powered.clear()
    sinceSwitch.clear()
  }

  onObservedChanged: if (posture) reset()
  onAccessErrorChanged: if (accessError && posture) reset()
  spacing: 8

  TaskValue {
    caption: "实收姿态"
    value: root.reading.hasReport ? root.reading.posture : root.reading.freshness || "等待同步"
  }
  TaskValue {
    caption: "强化 / 弱化"
    value: (root.reading.powered ?? "—") + " / " + (root.reading.weakened ?? "—")
  }
  TaskText {
    text: root.viewModel.sentryPostureChecks[root.operation.id] ?? ""
    color: Theme.muted
    font.pixelSize: 14
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  TaskText {
    text: "本局核实值  ·  整数毫秒，未知留空"
    color: Theme.muted
    font.pixelSize: 14
  }

  component TimingRow: RowLayout {
    id: row
    required property string label
    required property string controlId
    property alias text: input.text
    function clear() { input.clear() }
    Layout.fillWidth: true
    spacing: 8
    TaskText {
      Layout.fillWidth: false
      Layout.preferredWidth: 98
      text: row.label
      font.pixelSize: 14
    }
    GlassField {
      id: input
      objectName: row.controlId
      Accessible.name: row.label + "（毫秒）"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      inputMethodHints: Qt.ImhDigitsOnly
      placeholderText: "未知"
    }
  }
  TimingRow { id: posture; label: "目标姿态累计"; controlId: "sentryPostureMs" }
  TimingRow { id: powered; label: "该姿态强化累计"; controlId: "sentryPoweredMs" }
  TimingRow { id: sinceSwitch; label: "距上次切换生效"; controlId: "sentrySinceSwitchMs" }
  TaskText {
    objectName: "sentryTimingReview"
    text: root.warning || root.timing.text || root.operation.detail || ""
    color: root.warning || root.timing.blocked || root.timing.overThreshold ? Theme.amber : Theme.muted
    font.pixelSize: 14
  }
  GlassButton {
    objectName: "reviewSentrySwitch"
    Layout.fillWidth: true
    enabled: root.operation.posture === true && !root.warning && !root.timing.blocked
    text: root.operation.poweredPosture && root.timing.poweredRemainingMs === 0
          ? "该姿态强化额度已用尽" : root.timing.blocked ? "时限未满足" : "继续核对方式和费用"
    highlighted: true
    onClicked: root.confirmed = {
      postureMs: posture.text, poweredMs: powered.text, sinceSwitchMs: sinceSwitch.text,
      hint: root.timing.text || "时长未填，须在官方端核实切换条件。"
    }
  }
}
