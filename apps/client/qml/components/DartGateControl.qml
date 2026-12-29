import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.dartReading
  readonly property string accessError: viewModel.sessionReading.dartErrors?.dartGate ?? "请等待本局身份。"
  readonly property bool ready: !accessError && reading.reviewOpening === true && !!reading.targetId
  readonly property string terms: [viewModel.draftContext, reading.targetId, reading.gateCode,
                                    reading.generatedCount, ready, accessError,
                                    viewModel.commandStates.dartGate?.requestId].join("|")
  property var draft: null
  property string refusal: ""
  signal submitted()
  signal back()
  spacing: 9

  function clear() {
    draft = null
    cooldown.checked = false
    refusal = ""
  }

  function choose(count) {
    clear()
    if (ready)
      draft = { context: viewModel.draftContext, target: reading.targetId, remaining: count }
  }

  function submit() {
    if (!ready || !draft?.remaining || !cooldown.checked)
      return
    const order = draft
    clear()
    const error = viewModel.openDartGate(order.context, order.target, order.remaining, true)
    if (error)
      refusal = "本次未发送  ·  " + error
    else
      submitted()
  }

  onTermsChanged: if (cooldown) clear()

  TaskText {
    text: root.refusal || root.accessError || root.viewModel.dartLimitsText
    color: root.refusal || !root.ready ? Theme.amber : Theme.muted
    font.pixelSize: 14
  }
  ColumnLayout {
    Layout.fillWidth: true
    visible: root.ready
    spacing: 8
    TaskText { text: "官方端核实的本次剩余机会" }
    RowLayout {
      Layout.fillWidth: true
      spacing: 8
      // 累计数只限定可填上限。不预填余额，实余为零时明确禁止申请。
      Repeater {
        model: root.ready ? root.reading.generatedCount + 1 : 0
        delegate: GlassButton {
          required property int index
          objectName: "verifyDartRemaining" + index
          Layout.fillWidth: true
          Layout.preferredWidth: 1
          Layout.minimumWidth: 0
          selected: root.draft?.remaining === index
          text: index + " 次"
          onClicked: root.choose(index)
        }
      }
    }
    TaskText {
      visible: root.draft?.remaining === 0
      text: "开闸机会已用尽。"
      color: Theme.amber
      font.pixelSize: 14
    }
    GlassCheck {
      id: cooldown
      objectName: "verifyDartCooldown"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      enabled: !!root.draft?.remaining
      text: "已核实本次开闸不受冷却限制"
    }
    GlassButton {
      objectName: "requestDartGate"
      Layout.fillWidth: true
      text: (root.width < 215 ? "开闸 · " : "确认开闸 · ") + (root.reading.target ?? "—")
      enabled: root.ready && !!root.draft?.remaining && cooldown.checked
      highlighted: true
      onClicked: root.submit()
    }
  }
  GlassButton {
    objectName: "backFromDartGate"
    Layout.fillWidth: true
    text: root.ready ? "放弃并返回" : "返回飞镖"
    onClicked: root.back()
  }
}
