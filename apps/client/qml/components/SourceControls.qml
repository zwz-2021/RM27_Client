import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0

// 位置固定，连点停止不会触发重启。变更身份只走底栏的断开并重选。
RowLayout {
  id: root
  required property ClientViewModel viewModel
  spacing: 10

  GlassButton {
    objectName: "startButton"
    Layout.fillWidth: true
    text: "启动数据源"
    enabled: root.viewModel.canStart
    highlighted: enabled
    onClicked: root.viewModel.start()
  }
  GlassButton {
    objectName: "stopButton"
    Layout.fillWidth: true
    text: "停止数据源"
    enabled: root.viewModel.active
    onClicked: root.viewModel.stop()
  }
}
