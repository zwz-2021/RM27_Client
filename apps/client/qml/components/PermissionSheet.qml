import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

SettingsSheet {
  id: root
  required property ClientViewModel viewModel
  required property string identity
  title: "本机许可"
  subtitle: viewModel.seatText
  readonly property var session: viewModel.sessionReading

  TaskText {
    objectName: "accessIdentity"
    text: "接入编号 " + root.viewModel.configuredRobotId + "　·　" + root.identity
    font.bold: true
    color: root.session.identityReady ? Theme.white : Theme.amber
  }
  TaskText {
    objectName: "actionFeedbackLabel"
    visible: !!text
    text: root.viewModel.actionFeedback
    color: Theme.muted
  }
  ColumnLayout {
    Layout.fillWidth: true
    spacing: 2
    Repeater {
      model: root.viewModel.operationPermissions
      delegate: Rectangle {
        id: line
        required property var modelData
        readonly property string reason: root.session.accessErrors?.[modelData.key] ?? "等待核对"
        Layout.fillWidth: true
        implicitHeight: Math.max(45, details.implicitHeight + 16)
        color: modelData.configured ? "#1927a9bd" : "#3305090d"
        RowLayout {
          id: details
          x: 14
          width: parent.width - 28
          anchors.verticalCenter: parent.verticalCenter
          spacing: 16
          TaskText {
            text: line.modelData.title
            Layout.preferredWidth: 159
            Layout.fillWidth: false
            font.bold: true
          }
          TaskText {
            text: line.modelData.configured ? "已登记" : "未登记"
            color: line.modelData.configured ? Theme.aqua : Theme.muted
            Layout.preferredWidth: 74
            Layout.fillWidth: false
          }
          TaskText {
            objectName: "access_" + line.modelData.key
            text: line.reason || "身份与许可已核对"
            Accessible.name: line.modelData.title + (line.modelData.configured ? " · 已登记" : " · 未登记")
                             + " · " + text
            color: !line.modelData.configured ? Theme.muted : line.reason ? Theme.amber : Theme.white
          }
        }
      }
    }
  }
  TaskText {
    text: "这里只查本机登记。实际发送前还会核对比赛阶段、数据时效和操作条件。"
    font.pixelSize: 14
    color: Theme.muted
  }
}
