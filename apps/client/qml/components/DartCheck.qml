import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property int target: 0
  property string result: ""
  property string action: ""
  property bool hitVerified: false
  property string context: ""
  property string refusal: ""
  readonly property var targetState: viewModel.commandStates.dartTarget
  readonly property string accessError: viewModel.draftContext
                                        ? viewModel.operationAccessError("dartTarget") : "请等待本局身份。"

  // 0 表示还未选择。目标编号从 1 开始，界面下标从 0 开始。
  function refresh()
  {
    action = target ? viewModel.dartTargetAction(target) : ""
    if (target === 0) {
      result = ""
      return
    }
    const label = viewModel.dartTargets[target - 1]
    result = label + " · " + viewModel.checkDartTarget(target)
  }

  function selectTarget(targetId)
  {
    hitVerified = false
    opened.clear()
    context = targetId ? viewModel.draftContext : ""
    refusal = ""
    target = targetId
    refresh()
  }

  function submitTarget()
  {
    const candidate = target
    const draft = context
    selectTarget(0)
    refusal = viewModel.selectDartTarget(draft, candidate)
  }

  function submitRetarget()
  {
    const draft = context
    const candidate = target
    const seconds = opened.text
    const verified = hitVerified
    selectTarget(0)
    refusal = viewModel.retargetDartAfterHit(draft, candidate, seconds, verified, verified)
  }

  onVisibleChanged: if (!visible) selectTarget(0)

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
    text: "试选飞镖目标 · 确认前不发送"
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
  Button {
    objectName: "sendDartTarget"
    Accessible.id: objectName
    visible: root.action === "select" && !root.accessError
    enabled: visible && root.targetState?.observation !== "waiting"
    text: root.target ? "确认选择 · " + root.viewModel.dartTargets[root.target - 1] : ""
    onClicked: root.submitTarget()
  }
  Flow {
    Layout.fillWidth: true
    visible: root.action === "retarget" && !root.accessError
    spacing: 6
    onVisibleChanged: {
      if (!visible) {
        root.hitVerified = false
        opened.clear()
      }
    }
    TextField {
      id: opened
      objectName: "retargetOpenedSeconds"
      Accessible.id: objectName
      Accessible.name: "本次完全开启时比赛已过秒数"
      placeholderText: "完全开启时比赛已过秒数"
      inputMethodHints: Qt.ImhDigitsOnly
      onTextChanged: root.hitVerified = false
    }
    Button {
      objectName: "verifyDartHit"
      Accessible.id: objectName
      text: "已核实本次开闸命中前哨且未改选"
      enabled: opened.text.length > 0
      highlighted: root.hitVerified
      onClicked: root.hitVerified = true
    }
    Button {
      objectName: "confirmDartRetarget"
      Accessible.id: objectName
      text: root.target ? "确认改选 · " + root.viewModel.dartTargets[root.target - 1] : ""
      enabled: root.hitVerified && root.targetState?.observation !== "waiting"
      onClicked: root.submitRetarget()
    }
  }
  Label {
    objectName: "dartTargetRefusal"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    wrapMode: Text.Wrap
    visible: text.length > 0
    text: root.refusal || root.accessError
    color: "#8b3b0f"
  }
  Label {
    objectName: "dartTargetProgress"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    wrapMode: Text.Wrap
    visible: text.length > 0
    text: root.targetState ? root.viewModel.dartTargets[root.targetState.commandId - 1]
                              + " · " + root.targetState.text : ""
  }
  DartGateControl {
    Layout.fillWidth: true
    viewModel: root.viewModel
  }
  DartLaunchControl {
    Layout.fillWidth: true
    viewModel: root.viewModel
  }
}
