import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  signal finished()
  property var order: null
  property string refusal: ""
  readonly property string accessError: viewModel.operationAccessError("remoteHeal")
  readonly property var health: viewModel.dynamicReading.currentHealth
  Layout.fillWidth: true
  spacing: 8

  function invalidate() {
    if (order)
      refusal = "本次条件已变化，请重新核对。"
    order = null
  }

  function review() {
    const offer = viewModel.reviewRemoteHeal()
    refusal = offer.error || ""
    order = refusal ? null : offer
  }

  function submit() {
    const checked = order
    if (!checked)
      return
    order = null
    refusal = viewModel.requestRemoteHeal(checked.context, checked.coins)
    if (!refusal)
      finished()
  }

  onHealthChanged: invalidate()
  Connections {
    target: root.viewModel
    function onRemoteHealChanged() { root.invalidate() }
    function onHeavyBalanceChanged() { root.invalidate() }
  }

  RowLayout {
    Layout.fillWidth: true
    TaskText { text: "远程回血"; font.bold: true; font.pixelSize: 17 }
    GlassButton {
      text: "返回补给"
      Layout.preferredHeight: 30
      onClicked: root.finished()
    }
  }
  TaskText {
    objectName: "heavyRemoteHeal"
    visible: !root.order
    text: root.viewModel.remoteHealText
    color: Theme.muted
    lineHeight: 1.2
  }
  ColumnLayout {
    Layout.fillWidth: true
    visible: !!root.order
    spacing: 7
    TaskValue {
      caption: "本次费用"
      value: root.order ? root.order.coins + " 金币" : ""
      ink: Theme.aqua
    }
    TaskValue {
      caption: "按当前基地折算"
      value: root.order?.percent ? "上限的 " + root.order.percent + "%" : "比例未知"
    }
    TaskValue {
      caption: "预计回血"
      value: root.order?.gain !== undefined ? "+" + root.order.gain + " 点  →  " + root.order.after : "无法估算"
    }
    TaskText {
      color: Theme.amber
      font.pixelSize: 14
      text: root.order ? "确认后 " + root.order.delaySeconds
            + " 秒生效，期间战亡失效且不退金币。实际回血量以服务器结算为准。" : ""
    }
  }
  TaskText {
    objectName: "remoteHealRefusal"
    visible: !!text
    color: Theme.amber
    text: root.accessError || root.refusal
  }
  RowLayout {
    Layout.fillWidth: true
    visible: !root.accessError
    GlassButton {
      objectName: "reviewRemoteHeal"
      text: "核对回血"
      Layout.fillWidth: true
      Layout.preferredWidth: 112
      enabled: !root.order
      onClicked: root.review()
    }
    GlassButton {
      objectName: "submitRemoteHeal"
      text: root.order ? "确认回血  ·  " + root.order.coins + " 金币" : "确认回血"
      Layout.fillWidth: true
      Layout.preferredWidth: 170
      enabled: !!root.order
      highlighted: enabled
      onClicked: root.submit()
    }
  }
}
