import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.dartReading
  readonly property string accessError: viewModel.sessionReading.dartErrors?.dartTarget ?? "请等待本局身份。"
  readonly property string terms: [viewModel.draftContext, reading.targetId, reading.gateCode,
                                    reading.reviewLaunch, accessError,
                                    viewModel.commandStates.dartTarget?.requestId].join("|")
  readonly property bool retargeting: draft?.action === "retarget"
  property var draft: null
  property string refusal: ""
  signal submitted()
  signal back()
  spacing: 6

  function clear() {
    draft = null
    refusal = ""
  }

  // 界面下标从 0 开始。编号、当前门态下的用途和核对依据一起保存，不从实收目标预选。
  function choose(index) {
    const target = index + 1
    refusal = ""
    draft = {
      id: target, label: viewModel.dartTargets[index], context: viewModel.draftContext,
      action: viewModel.dartTargetAction(target), detail: viewModel.checkDartTarget(target)
    }
  }

  function submit(action, openedAt, hit, unused) {
    const checked = draft
    if (!checked || accessError || checked.action !== action)
      return
    clear()
    const error = action === "retarget"
      ? viewModel.retargetDartAfterHit(checked.context, checked.id, openedAt, hit, unused)
      : viewModel.selectDartTarget(checked.context, checked.id)
    if (error)
      refusal = "本次未发送  ·  " + error + " 请重新试选。"
    else
      submitted()
  }

  onTermsChanged: clear()

  // 闭闸时五个试选位置保持不动。连点只更新高亮，确认永远在目标清单下方。
  ColumnLayout {
    Layout.fillWidth: true
    visible: !root.retargeting
    spacing: 5
    TaskText {
      text: "试选目标　·　确认只选目标，不开闸"
      color: Theme.muted
      font.pixelSize: 14
    }
    Repeater {
      model: root.viewModel.dartTargets
      delegate: GlassButton {
        required property int index
        required property string modelData
        Layout.fillWidth: true
        Layout.preferredHeight: 34
        objectName: "dartPick" + (index + 1)
        text: (index + 1) + "  ·  " + modelData
        selected: root.draft?.id === index + 1
        onClicked: root.choose(index)
      }
    }
  }
  TaskValue {
    visible: root.retargeting
    caption: "拟改选"
    value: root.draft?.label ?? ""
    ink: Theme.aqua
  }
  TaskText {
    objectName: "dartTargetCheck"
    text: root.refusal || root.accessError || root.draft?.detail || "未试选　·　请核对上方实收目标"
    color: root.refusal || root.accessError || (root.draft && !root.draft.action) ? Theme.amber : Theme.muted
    font.pixelSize: 14
  }
  GlassButton {
    objectName: "sendDartTarget"
    Layout.fillWidth: true
    visible: !root.retargeting
    enabled: root.draft?.action === "select" && !root.accessError
    highlighted: enabled
    text: enabled ? (root.width < 215 ? "确认 · " : "确认选择 · ") + root.draft.label : "确认选择"
    onClicked: root.submit("select", "", false, false)
  }
  // 同次开闸改选仍需逐项核实。重新试选即销毁本次填写的时刻、命中和余次。
  Loader {
    Layout.fillWidth: true
    active: root.retargeting && !root.accessError
    visible: active
    sourceComponent: DartRetarget {
      targetName: root.draft?.label ?? ""
      onConfirmed: (seconds, hit, unused) => root.submit("retarget", seconds, hit, unused)
    }
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 8
    GlassButton {
      visible: !!root.draft
      objectName: "reviseDartTarget"
      Layout.fillWidth: true
      text: root.retargeting ? "重新试选" : "清空试选"
      onClicked: root.clear()
    }
    GlassButton {
      objectName: "backFromDartTarget"
      Layout.fillWidth: true
      text: "放弃并返回"
      onClicked: root.back()
    }
  }
}
