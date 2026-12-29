import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "Theme.js" as Theme

// P-005 每次收包刷新提示。计时只用于收起文字，不代表判罚生效、结束或复活资格。
Label {
  id: root
  required property ClientViewModel viewModel
  required property bool inHeader
  readonly property var sample: viewModel.penaltyReading
  readonly property bool trusted: viewModel.sessionReading.identityReady === true
  readonly property bool received: trusted && sample.received === true

  objectName: "penaltyNotice"
  Accessible.id: objectName
  readonly property bool pending: received && displayTime.running
  readonly property string fullText: received ? "最近判罚  ·  " + viewModel.penaltyStatusText + "    "
                                               + viewModel.penaltySummary + "    ·    对象未知" : ""
  visible: enabled && pending
  text: !received || !inHeader ? fullText : "判罚 · " + viewModel.penaltyStatusText
        + "　对象未知　" + (sample.penaltyEffectSec ?? "—") + " 秒　数量 " + (sample.totalPenaltyNum ?? "—")
  Accessible.description: fullText
  HoverHandler { id: hover }
  ToolTip.visible: visible && hover.hovered && root.inHeader
  ToolTip.text: fullText
  textFormat: Text.PlainText
  horizontalAlignment: Text.AlignHCenter
  wrapMode: inHeader ? Text.NoWrap : Text.Wrap
  elide: Text.ElideRight
  padding: inHeader ? 4 : 7
  leftPadding: inHeader ? 7 : 14
  rightPadding: leftPadding
  font.family: Theme.bodyFont
  font.bold: true
  font.pixelSize: inHeader ? 14 : 15
  color: Theme.amber
  background: Rectangle {
    color: "#ed211e19"
    border.color: "#cba361"
    radius: 2
  }
  onTrustedChanged: if (!trusted) displayTime.stop()
  Connections {
    target: root.viewModel
    function onPenaltyReadingChanged() {
      if (root.trusted && root.viewModel.penaltyReading.received)
        displayTime.restart()
      else
        displayTime.stop()
    }
  }
  Timer {
    id: displayTime
    interval: 4200
  }
}
