import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  signal finished()
  property int calibreMm: 0
  property string context: ""
  property string refusal: ""
  readonly property string accessError: calibreMm
    ? viewModel.operationAccessError(calibreMm === 17 ? "exchange17mm" : "exchange42mm") : ""
  readonly property string ammo: String(viewModel.dynamicReading.remainingAmmo ?? "")
  readonly property string balance: viewModel.heavyBalance
  readonly property string quote: balance && calibreMm && rounds.text
    ? viewModel.checkAmmoExchange(calibreMm, rounds.text) : ""
  Layout.fillWidth: true
  spacing: 7

  function reset() {
    context = ""
    refusal = ""
  }

  function verify() {
    refusal = viewModel.verifyAmmoExchange(calibreMm, rounds.text, quota.text)
    context = refusal ? "" : viewModel.draftContext
  }

  function submit() {
    const reviewed = context
    context = ""
    refusal = viewModel.requestAmmoExchange(reviewed, calibreMm, rounds.text, quota.text, true)
    if (!refusal)
      finished()
  }

  onAmmoChanged: reset()
  onBalanceChanged: reset()
  onCalibreMmChanged: {
    reset()
    rounds.clear()
    quota.clear()
  }
  Connections {
    target: root.viewModel
    function onBasicStateChanged() {
      // 有效期按本机上报复核。条件消失即撤销确认，恢复后也不自动启用旧报价。
      if (root.context)
        root.verify()
    }
  }

  RowLayout {
    Layout.fillWidth: true
    TaskText { text: "普通兑换"; font.bold: true; font.pixelSize: 17 }
    GlassButton {
      text: "返回补给"
      Layout.preferredHeight: 30
      onClicked: root.finished()
    }
  }
  RowLayout {
    Layout.fillWidth: true
    Repeater {
      model: [17, 42]
      delegate: GlassButton {
        required property int modelData
        objectName: "ordinary" + modelData
        Layout.fillWidth: true
        text: modelData + " mm"
        selected: root.calibreMm === modelData
        onClicked: root.calibreMm = modelData
      }
    }
  }
  GridLayout {
    visible: root.calibreMm > 0
    Layout.fillWidth: true
    columns: 2
    rowSpacing: 3
    TaskText {
      text: "本次发数"
      color: Theme.muted
      font.pixelSize: 14
    }
    TaskText {
      text: "全队剩余额度（发）"
      color: Theme.muted
      font.pixelSize: 14
    }
    GlassField {
      id: rounds
      objectName: "ordinaryRounds"
      Accessible.name: placeholderText
      Layout.fillWidth: true
      Layout.preferredWidth: 115
      Layout.minimumWidth: 0
      font.pixelSize: 14
      inputMethodHints: Qt.ImhDigitsOnly
      placeholderText: "本次发数"
      onTextChanged: root.reset()
    }
    GlassField {
      id: quota
      objectName: "ordinaryQuota"
      Accessible.name: "全队剩余额度（发）"
      Layout.fillWidth: true
      Layout.preferredWidth: 160
      Layout.minimumWidth: 0
      font.pixelSize: 14
      inputMethodHints: Qt.ImhDigitsOnly
      placeholderText: "含本次，以官方为准"
      onTextChanged: root.reset()
    }
  }
  TaskText {
    objectName: "ordinaryQuote"
    text: root.quote || "按口径填写官方记录的全队剩余额度，含本次。"
    font.pixelSize: 14
    color: Theme.aqua
  }
  TaskText {
    objectName: "ordinaryBuff"
    text: root.viewModel.exchangeBuffText
    color: Theme.muted
    font.pixelSize: 14
  }
  TaskText {
    objectName: "ordinaryRefusal"
    text: root.accessError || root.refusal
    visible: !!text
    color: Theme.amber
    font.pixelSize: 14
  }
  RowLayout {
    Layout.fillWidth: true
    visible: !!root.calibreMm && !root.accessError
    // 两个热区固定分开，连续点核实不会触到实际扣费按钮。
    GlassButton {
      objectName: "verifyOrdinaryField"
      Layout.fillWidth: true
      Layout.preferredWidth: 146
      text: root.context ? "已核实增益点与额度" : "核实增益点与额度"
      font.pixelSize: 14
      enabled: !!rounds.text && !!quota.text && !root.context
      onClicked: root.verify()
    }
    GlassButton {
      objectName: "submitOrdinary"
      Layout.fillWidth: true
      Layout.preferredWidth: 136
      enabled: !!root.context
      highlighted: enabled
      font.pixelSize: 14
      text: "确认兑换 " + root.calibreMm + " mm"
      onClicked: root.submit()
    }
  }
}
