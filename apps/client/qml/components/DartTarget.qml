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
  property var draft: null
  property string refusal: ""
  signal submitted()
  signal back()
  spacing: 8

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

  ColumnLayout {
    Layout.fillWidth: true
    visible: !root.draft
    spacing: 8
    TaskText {
      text: root.refusal || root.accessError || "试选目标  ·  确认前不会发送"
      color: root.refusal || root.accessError ? Theme.amber : Theme.muted
      font.pixelSize: 14
    }
    Repeater {
      model: root.viewModel.dartTargets
      delegate: GlassButton {
        required property int index
        required property string modelData
        Layout.fillWidth: true
        objectName: "dartPick" + (index + 1)
        text: (index + 1) + "  ·  " + modelData
        onClicked: root.choose(index)
      }
    }
  }
  ColumnLayout {
    Layout.fillWidth: true
    visible: !!root.draft
    spacing: 10
    TaskValue { caption: "试选目标"; value: root.draft?.label ?? ""; ink: Theme.aqua }
    TaskText {
      objectName: "dartTargetCheck"
      text: root.draft?.detail ?? ""
      color: root.draft?.action ? Theme.muted : Theme.amber
    }
    TaskText {
      visible: !!root.accessError
      text: root.accessError
      color: Theme.amber
      font.pixelSize: 14
    }
    TaskText {
      visible: root.draft?.action === "select"
      text: "本次只选目标，开闸与发射需分别确认。"
      color: Theme.muted
      font.pixelSize: 14
    }
    GlassButton {
      objectName: "sendDartTarget"
      Layout.fillWidth: true
      visible: root.draft?.action === "select"
      enabled: visible && !root.accessError
      highlighted: true
      text: (root.width < 215 ? "确认 · " : "确认选择 · ") + (root.draft?.label ?? "")
      onClicked: root.submit("select", "", false, false)
    }
    Loader {
      Layout.fillWidth: true
      active: root.draft?.action === "retarget" && !root.accessError
      visible: active
      sourceComponent: DartRetarget {
        targetName: root.draft?.label ?? ""
        onConfirmed: (seconds, hit, unused) => root.submit("retarget", seconds, hit, unused)
      }
    }
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 8
    GlassButton {
      visible: !!root.draft
      objectName: "reviseDartTarget"
      Layout.fillWidth: true
      text: "重新试选"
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
