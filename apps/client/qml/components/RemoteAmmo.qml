import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  signal finished()
  property int calibreMm: 0
  property var order: null
  property string refusal: ""
  readonly property string accessError: calibreMm
    ? viewModel.operationAccessError(calibreMm === 17 ? "remoteAmmo17mm" : "remoteAmmo42mm") : ""
  readonly property string ammo: String(viewModel.dynamicReading.remainingAmmo ?? "")
  Layout.fillWidth: true
  spacing: 7

  function invalidate() {
    order = null
    refusal = ""
  }

  function review() {
    const offer = viewModel.reviewRemoteAmmo(calibreMm, quota.text)
    refusal = offer.error || ""
    order = refusal ? null : offer
  }

  function submit() {
    const checked = order
    if (!checked)
      return
    order = null
    refusal = viewModel.requestRemoteAmmo(checked.context, checked.calibreMm, checked.teamRoundsLeft)
    if (!refusal)
      finished()
  }

  onCalibreMmChanged: {
    quota.clear()
    invalidate()
  }
  onAmmoChanged: invalidate()
  Connections {
    target: root.viewModel
    function onRemoteAmmoChanged() { root.invalidate() }
    function onHeavyBalanceChanged() { root.invalidate() }
    function onCommandsChanged() {
      // 普通兑换与远程补弹共享串行限制，以会话当前判断为准。
      if (root.order)
        root.review()
    }
  }

  RowLayout {
    Layout.fillWidth: true
    TaskText { text: "远程补弹"; font.bold: true; font.pixelSize: 17 }
    GlassButton {
      text: "返回补给"
      Layout.preferredHeight: 30
      onClicked: root.finished()
    }
  }
  TaskText {
    objectName: "heavyRemoteAmmo"
    text: root.viewModel.remoteAmmoText
    font.pixelSize: 14
    color: Theme.muted
  }
  RowLayout {
    Layout.fillWidth: true
    Repeater {
      model: [17, 42]
      delegate: GlassButton {
        required property int modelData
        objectName: "reviewRemote" + modelData
        Layout.fillWidth: true
        text: modelData + " mm"
        selected: root.calibreMm === modelData
        onClicked: root.calibreMm = modelData
      }
    }
  }
  RowLayout {
    Layout.fillWidth: true
    visible: !!root.calibreMm
    TaskText {
      text: "全队剩余额度（发）"
      font.pixelSize: 14
      color: Theme.muted
    }
    GlassField {
      id: quota
      objectName: "remoteTeamRounds"
      Accessible.name: "本口径全队剩余额度（发）"
      Layout.preferredWidth: 145
      font.pixelSize: 14
      inputMethodHints: Qt.ImhDigitsOnly
      placeholderText: "含本次，人工核实"
      onTextChanged: root.invalidate()
    }
  }
  TaskValue {
    visible: !!root.order
    caption: "本次核价"
    value: root.order ? root.order.calibreMm + " mm  ·  " + root.order.rounds
                        + " 发  ·  " + root.order.coins + " 金币" : ""
    ink: Theme.aqua
  }
  TaskText {
    objectName: "remoteAmmoRefusal"
    visible: !!text
    text: root.accessError || root.refusal
    color: Theme.amber
    font.pixelSize: 14
  }
  RowLayout {
    visible: !!root.calibreMm && !root.accessError
    Layout.fillWidth: true
    GlassButton {
      objectName: "priceRemoteAmmo"
      Layout.fillWidth: true
      text: "核对补弹"
      enabled: !!quota.text && !root.order
      onClicked: root.review()
    }
    GlassButton {
      objectName: "submitRemoteAmmo"
      Layout.fillWidth: true
      text: "确认补弹"
      enabled: !!root.order
      highlighted: enabled
      onClicked: root.submit()
    }
  }
}
