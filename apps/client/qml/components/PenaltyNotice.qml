import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "Theme.js" as Theme

// P-005 每次收包刷新提示。计时只用于收起文字，不代表判罚生效、结束或复活资格。
Label {
  id: root
  required property ClientViewModel viewModel
  readonly property bool trusted: viewModel.sessionReading.identityReady === true
  readonly property bool received: trusted && viewModel.penaltyReading.received === true

  objectName: "penaltyNotice"
  Accessible.id: objectName
  visible: enabled && received && displayTime.running
  text: received ? "最近判罚  ·  " + viewModel.penaltyStatusText + "    "
                   + viewModel.penaltySummary + "    ·    对象未知" : ""
  textFormat: Text.PlainText
  horizontalAlignment: Text.AlignHCenter
  wrapMode: Text.Wrap
  padding: 7
  leftPadding: 14
  rightPadding: 14
  font.family: Theme.bodyFont
  font.bold: true
  font.pixelSize: 15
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
