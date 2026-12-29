import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property bool controllerForwarding: false
  signal showBuffs()

  spacing: 16

  function connectionHint()
  {
    if (viewModel.preview) {
      return "内置心跳仅用于界面预览。"
    }
    if (!viewModel.commanderSeat) {
      return "订阅就绪后仍需等待数据。请留意各项接收状态。"
    }
    return viewModel.videoReception
      ? "指挥席按空中编号接入。请在现场确认收到的图源和朝向。"
      : "指挥席按空中编号接入。当前配置未启用主图传。"
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 12
    Rectangle {
      color: "#202528"
      radius: 3
      Layout.preferredWidth: 246
      Layout.preferredHeight: 50
      SourceControls {
        anchors.fill: parent
        anchors.margins: 5
        viewModel: root.viewModel
      }
    }
    Button {
      objectName: "buffDetailsButton"
      Accessible.id: objectName
      text: "查看增益"
      visible: root.viewModel.infantrySeat
      onClicked: root.showBuffs()
    }
    Label {
      objectName: "heavyControlLabel"
      Accessible.id: objectName
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      visible: root.viewModel.heavySeat
      text: root.controllerForwarding ? "重装控制 · 控制器转发已启用，手动输入已锁定"
                                      : "重装控制 · " + root.viewModel.heavyControlText
      color: "#29486b"
      wrapMode: Text.Wrap
    }
    Label {
      Layout.fillWidth: true
      visible: !root.viewModel.infantrySeat && !root.viewModel.heavySeat
      text: root.connectionHint()
      color: "#526078"
      wrapMode: Text.Wrap
    }
    Label {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      visible: root.viewModel.infantrySeat
      objectName: "customByteSummary"
      Accessible.id: objectName
      text: "自定义下行 · " + root.viewModel.customByteSummary
      textFormat: Text.PlainText
      color: "#334155"
      font.weight: Font.DemiBold
      horizontalAlignment: Text.AlignRight
      wrapMode: Text.Wrap
    }
  }
}
