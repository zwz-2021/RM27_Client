import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property int target: 0
  property string result: ""

  // 0 表示还未选择。目标编号从 1 开始，界面下标从 0 开始。
  function refresh()
  {
    if (target === 0) {
      result = ""
      return
    }
    const label = viewModel.dartTargets[target - 1]
    result = label + " · " + viewModel.checkDartTarget(target)
  }

  function selectTarget(targetId)
  {
    target = targetId
    refresh()
  }

  Connections {
    target: root.viewModel

    function onDraftContextChanged()
    {
      root.selectTarget(0)
    }

    function onDartReadingChanged()
    {
      root.refresh()
    }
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
        readonly property int targetId: index + 1
        objectName: "dartPick" + targetId
        Accessible.id: objectName
        text: modelData
        highlighted: root.target === targetId
        onClicked: root.selectTarget(targetId)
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
