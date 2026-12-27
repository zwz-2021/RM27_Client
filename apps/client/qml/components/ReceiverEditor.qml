import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
  readonly property bool editable: !viewModel.active

  visible: root.viewModel.personalConfigPath.length > 0
  padding: 12
  ColumnLayout {
    anchors.fill: parent
    RowLayout {
      Layout.fillWidth: true
      Label { text: "接收机器人" }
      ComboBox {
        id: receiverBox
        objectName: "receiverRobotBox"
        Accessible.name: "接收机器人"
        enabled: root.editable
        model: root.viewModel.receiverChoices
        textRole: "label"
        valueRole: "id"
        implicitContentWidthPolicy: ComboBox.WidestTextWhenCompleted
        // 身份改变或开始连接时撤回未保存的选择。单纯停止不会改写个人文件。
        function restoreSelection()
        {
          currentIndex = indexOfValue(root.viewModel.configuredRobotId)
        }

        Component.onCompleted: restoreSelection()
        Connections {
          target: root.viewModel
          function onIdentityChanged()
          {
            receiverBox.restoreSelection()
          }
          function onStateChanged()
          {
            if (root.viewModel.active) {
              receiverBox.restoreSelection()
            }
          }
        }
      }
      Button {
        objectName: "saveReceiverButton"
        text: "保存步兵只读配置"
        enabled: root.editable && receiverBox.currentIndex >= 0
        onClicked: root.viewModel.saveInfantryConfig(receiverBox.currentValue)
      }
    }
    Label {
      Layout.fillWidth: true
      text: (root.viewModel.active ? "停止数据源后可修改 · " : "个人配置 · ") + root.viewModel.personalConfigPath
      textFormat: Text.PlainText
      color: "#526078"
      wrapMode: Text.WrapAnywhere
    }
    Label {
      objectName: "configFeedbackLabel"
      Layout.fillWidth: true
      text: root.viewModel.configFeedback
      textFormat: Text.PlainText
      visible: text.length > 0
      wrapMode: Text.WrapAnywhere
    }
  }
}
