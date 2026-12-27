import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property int target: 0
  property string result: ""

  function refresh() {
    result = target ? viewModel.dartTargets[target - 1] + " · " + viewModel.checkDartTarget(target) : ""
  }

  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.target = 0; root.refresh() }
    function onDartReadingChanged() { root.refresh() }
  }

  Label {
    objectName: "dartNotices"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    text: root.viewModel.dartNotices
    visible: text.length > 0
    color: "#694510"
  }
  Label {
    objectName: "dartActionLimits"
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    text: root.viewModel.dartLimitsText
    color: "#694510"
  }
  Label {
    text: "核对飞镖目标 · 仅本地，不发送"
    color: "#526078"
  }
  Flow {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 6
    Repeater {
      model: root.viewModel.dartTargets
      Button {
        required property int index
        required property string modelData
        objectName: "dartPick" + (index + 1)
        Accessible.id: objectName
        text: modelData
        highlighted: root.target === index + 1
        onClicked: {
          root.target = index + 1
          root.refresh()
        }
      }
    }
  }
  Label {
    objectName: "dartTargetCheck"
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    visible: text.length > 0
    text: root.result
  }
}
