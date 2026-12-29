import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property string progress
  required property bool showWithdrawal
  signal withdraw()
  readonly property var offer: viewModel.respawnOffer
  readonly property bool immediate: offer.key === "immediateRespawn"
  readonly property var cost: viewModel.respawnReading.goldCostForRespawn
  readonly property var free: viewModel.commandStates.confirmRespawn
  readonly property var paid: viewModel.commandStates.immediateRespawn
  readonly property bool pending: [free, paid].some(command =>
    command?.delivery === "submitted" || command?.observation === "waiting")
  readonly property real ratio: viewModel.respawnProgressRatio
  property var approval: null
  property string refusal: ""
  Layout.fillWidth: true
  spacing: 9

  function reset() {
    approval = null
    refusal = ""
  }

  function review() {
    refusal = ""
    approval = { context: viewModel.draftContext, key: offer.key, price: offer.price }
  }

  function submit() {
    const checked = approval
    reset()
    if (!checked)
      return
    // 到达传输层时仍可能有新报文在途。拒绝就撤销本次核实，等操作手重新核对，不补发。
    const error = viewModel.requestRespawn(checked.context, checked.key, checked.price)
    refusal = error ? "本次未发送  ·  " + error : ""
  }

  // 读条走满不代表复活。新生命由静态存活上报触发，届时整个窗随草稿一起回收。
  onOfferChanged: reset()
  onPendingChanged: reset()
  Connections {
    target: root.viewModel
    function onHeavyBalanceChanged() { if (root.immediate) root.reset() }
    function onPaidRespawnChanged() { if (root.immediate) root.reset() }
  }

  TaskText {
    text: "战亡   ·   等待复活"
    color: Theme.amber
    font.bold: true
  }
  TaskValue { caption: "读条进度"; value: root.progress }
  Rectangle {
    Layout.fillWidth: true
    Layout.leftMargin: 3
    Layout.bottomMargin: 5
    height: 6
    visible: root.ratio >= 0
    color: "#50585c"
    transform: Matrix4x4 {
      matrix: Qt.matrix4x4(1, -0.46, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    }
    Rectangle {
      width: parent.width * Math.max(0, Math.min(1, root.ratio))
      height: parent.height
      color: "#9ae9ef"
    }
  }
  TaskValue {
    caption: "免费复活"
    readonly property var allowed: root.viewModel.respawnReading.canFreeRespawn
    value: allowed === undefined ? "许可未提供" : allowed ? "裁判系统已许可" : "暂未许可"
    ink: root.offer.key === "confirmRespawn" ? Theme.aqua : Theme.white
  }
  TaskText {
    text: root.viewModel.freeRespawnText
    color: Theme.muted
    font.pixelSize: 14
  }
  TaskValue {
    caption: "立即复活"
    readonly property var allowed: root.viewModel.respawnReading.canPayForRespawn
    value: allowed !== true ? (allowed === false ? "暂未许可" : "许可未提供")
           : root.cost !== undefined ? "实收报价 " + root.cost + " 金币" : "报价未提供"
    ink: root.immediate ? Theme.aqua : Theme.muted
  }
  TaskText {
    text: root.viewModel.paidRespawnText
    font.pixelSize: 14
    color: Theme.muted
  }
  TaskValue { caption: "现有金币"; value: root.viewModel.heavyBalance; ink: Theme.amber }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  TaskText {
    objectName: "respawnRefusal"
    visible: !!text
    text: root.refusal || root.offer.error || ""
    color: Theme.amber
    font.pixelSize: 14
  }
  RowLayout {
    Layout.fillWidth: true
    visible: (root.immediate || root.offer.key === "confirmRespawn") && !root.offer.error && !root.pending
    GlassButton {
      objectName: "reviewRespawn"
      text: root.immediate ? "核对实收价" : "核对免费资格"
      Layout.fillWidth: true
      enabled: !root.approval
      onClicked: root.review()
    }
    GlassButton {
      objectName: "confirmRespawn"
      text: root.immediate ? "确认支付 " + root.offer.price + " 金币" : "确认免费复活"
      font.pixelSize: root.immediate ? 14 : 15
      Layout.fillWidth: true
      enabled: !!root.approval
      highlighted: enabled
      property var pressedChoice: null
      onPressed: pressedChoice = root.approval
      onClicked: {
        if (pressedChoice && pressedChoice === root.approval)
          root.submit()
        pressedChoice = null
      }
      onCanceled: pressedChoice = null
    }
  }
  CommandReceipt { command: root.paid; actionText: "立即复活" }
  CommandReceipt { command: root.free; actionText: "免费复活" }
  GlassButton {
    visible: root.showWithdrawal
    Layout.fillWidth: true
    text: "G  ·  核对装配撤离"
    onClicked: root.withdraw()
  }
}
