import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property string initialKey
  readonly property var actions: [
    { key: "dartTarget", name: "目标", hint: "实收目标独立更新。相符不能证明由本机触发。" },
    { key: "dartGate", name: "开闸", hint: "开启中与完全开启分开看，实际余量和发射窗须另核。" },
    { key: "dartLaunch", name: "发射", hint: "命中事件无法关联本次发射。请核对官方记录。" }
  ]
  property string selectedKey: initialKey
  readonly property var selection: actions.find(entry => entry.key === selectedKey)
  readonly property var request: viewModel.commandStates[selectedKey]
  readonly property string target: viewModel.dartTargets[(request?.commandId ?? 0) - 1] ?? "—"
  signal back()
  spacing: 10

  RowLayout {
    Layout.fillWidth: true
    spacing: 8
    Repeater {
      model: root.actions
      delegate: GlassButton {
        required property var modelData
        objectName: "review_" + modelData.key
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: 1
        selected: root.selectedKey === modelData.key
        text: modelData.name
        onClicked: root.selectedKey = modelData.key
      }
    }
  }
  CommandReceipt {
    command: root.request
    actionText: (root.selection?.name ?? "") + "  ·  " + root.target
  }
  TaskText {
    text: root.request ? root.selection?.hint ?? "" : "本局尚无这项请求。"
    color: Theme.muted
    font.pixelSize: 14
  }
  GlassButton {
    objectName: "backFromDartReceipt"
    Layout.fillWidth: true
    text: "返回飞镖"
    onClicked: root.back()
  }
}
