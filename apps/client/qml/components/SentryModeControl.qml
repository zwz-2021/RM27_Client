import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.sentryReading
  readonly property var report: reading.modeReport ?? ({})
  readonly property var request: viewModel.commandStates.sentryMode
  readonly property string previousId: request?.requestId ?? "0"
  readonly property string selectionError: reading.modeSelectionError ?? "等待本席身份"
  readonly property bool choosing: !selectionError && (!request || revising)
  property bool revising: false
  property var draft: null
  property string refusal: ""
  signal back()
  spacing: 10

  // 只从本次点选生成草稿。实收方式、开赛默认和上一次请求均不预填。
  function reset() {
    draft = null
    refusal = ""
    revising = false
  }

  function choose(mode) {
    if (!choosing)
      return
    refusal = ""
    if (draft?.mode === mode) {
      draft = null
      return
    }
    const review = viewModel.reviewSentryMode(mode)
    refusal = review.error ?? ""
    draft = refusal ? null : review
  }

  function submit() {
    if (!choosing || !draft)
      return
    const checked = draft
    draft = null
    const error = viewModel.selectSentryMode(checked.context, checked.previousId, checked.mode)
    // 传输层仍可能因新身份或比赛状态到达拒发。保留被拒的方式，和后来收到的方式分开。
    if (error) {
      refusal = "选择“" + checked.label + "”未发送。" + error + " 请重新选择并核对。"
      return
    }
    revising = false
  }

  onPreviousIdChanged: reset()
  onSelectionErrorChanged: reset()
  onVisibleChanged: if (!visible) reset()

  TaskValue {
    caption: "哨兵控制方式"
    value: String(root.viewModel.draftField.sentryId ?? "—")
    ink: Theme.aqua
  }
  TaskValue {
    objectName: "sentryModeReceived"
    caption: "实收"
    value: root.report.text ?? "未收到方式同步"
    ink: root.report.comparableMode ? Theme.white : Theme.muted
  }
  TaskValue {
    visible: root.report.surchargeCoins !== undefined
    caption: "每次干预附加费"
    value: (root.report.surchargeCoins ?? "—") + " 金币"
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }

  CommandReceipt {
    objectName: "sentryModeProgress"
    visible: !!root.request && !root.revising
    command: root.request
    actionText: "本机选择   " + (root.request?.modeLabel ?? "—")
  }
  TaskText {
    objectName: "sentryModeExplanation"
    text: root.refusal || root.selectionError || root.reading.selectionWindow || "等待本席身份"
    color: root.refusal || root.selectionError ? Theme.amber : Theme.muted
    font.pixelSize: 14
    visible: !!root.refusal || root.request?.observation !== "waiting"
  }
  ColumnLayout {
    visible: root.choosing
    Layout.fillWidth: true
    spacing: 10
    TaskText {
      visible: !root.refusal
      text: "未选择时本机不发送。开赛默认自动，实际方式以同步为准。"
      color: Theme.muted
      font.pixelSize: 14
    }
    RowLayout {
      spacing: 10
      Layout.fillWidth: true
      GlassButton {
        objectName: "sentryChooseAutomatic"
        text: "自动"
        Layout.fillWidth: true
        selected: root.draft?.mode === "automatic"
        onClicked: root.choose("automatic")
      }
      GlassButton {
        objectName: "sentryChooseSemiAutomatic"
        text: "半自动"
        Layout.fillWidth: true
        selected: root.draft?.mode === "semiAutomatic"
        onClicked: root.choose("semiAutomatic")
      }
    }
    TaskValue {
      caption: "本次待确认"
      value: root.draft?.label ?? "未选"
      ink: root.draft ? Theme.aqua : Theme.muted
    }
    GlassButton {
      objectName: "sentryConfirmMode"
      text: root.draft ? "确认选择" + root.draft.label : "确认选择"
      Layout.fillWidth: true
      enabled: !!root.draft
      highlighted: true
      onClicked: root.submit()
    }
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 8
    GlassButton {
      objectName: "backFromMode"
      text: root.draft ? "放弃并返回" : "返回哨兵"
      Layout.fillWidth: true
      onClicked: root.back()
    }
    GlassButton {
      objectName: "reviseSentryMode"
      visible: !!root.request && !root.choosing && !root.selectionError
      Layout.fillWidth: true
      text: "重新选择"
      onClicked: root.revising = true
    }
  }
}
