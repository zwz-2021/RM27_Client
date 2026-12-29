import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property string context: ""
  property string feedback: ""
  spacing: 10

  function inspect() {
    const result = viewModel.inspectHeavyControl(bytes.text)
    feedback = result.detail
    context = result.ok ? viewModel.draftContext : ""
  }

  function sendOnce() {
    const checked = context
    const payload = bytes.text
    // 先消费当次核对，失败时也不能重发。空输入在手动通道表示显式零字节。
    context = ""
    bytes.clear()
    feedback = viewModel.sendHeavyControlOnce(checked, payload)
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 10
    GlassField {
      id: bytes
      objectName: "heavyControlBytes"
      Accessible.name: "重装控制字节"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      font.pixelSize: 15
      placeholderText: "十六进制原字节，留空表示显式空块"
      onTextChanged: {
        root.context = ""
        root.feedback = ""
      }
    }
    GlassButton {
      objectName: "inspectHeavyBytes"
      text: "核对字节"
      onClicked: root.inspect()
    }
    GlassButton {
      objectName: "sendHeavyBytes"
      text: "确认发送一次"
      highlighted: enabled
      enabled: !!root.context && root.context === root.viewModel.draftContext
      onClicked: root.sendOnce()
    }
  }
  TaskText {
    objectName: "heavyControlResult"
    text: root.feedback || "只提交已核对的原字节，不自动补发。"
    color: root.context ? Theme.aqua : Theme.white
    font.pixelSize: 14
  }
}
