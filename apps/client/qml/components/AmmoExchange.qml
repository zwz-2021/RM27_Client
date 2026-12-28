import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property int calibre: 0
  property string quote: ""
  property string refusal: ""
  property string confirmedContext: ""

  function clearQuote()
  {
    calibre = 0
    quote = ""
    refusal = ""
    quota.clear()
    confirmedContext = ""
  }

  function calculate(calibreMm)
  {
    clearQuote()
    calibre = calibreMm
    quote = viewModel.checkAmmoExchange(calibreMm, rounds.text)
  }

  function submit()
  {
    // 点击即消耗本次核对，防止连点或断线后重用上一次额度。
    const context = confirmedContext
    confirmedContext = ""
    refusal = viewModel.requestAmmoExchange(context, calibre, rounds.text, quota.text, true)
    if (!refusal) {
      rounds.clear()
      clearQuote()
    }
  }

  onVisibleChanged: if (!visible) clearQuote()

  Connections {
    target: root.viewModel

    function onHeavyBalanceChanged()
    {
      if (root.calibre > 0) {
        root.calculate(root.calibre)
      }
    }

    function onDraftContextChanged()
    {
      rounds.clear()
      root.clearQuote()
    }
  }

  component ResourceLine: Label {
    Accessible.id: objectName
    Accessible.name: text
    textFormat: Text.PlainText
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
  }

  Flow {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 8
    TextField {
      id: rounds
      objectName: "ordinaryRounds"
      Accessible.id: objectName
      Accessible.name: "普通兑换发数"
      placeholderText: "普通兑换发数"
      inputMethodHints: Qt.ImhDigitsOnly
      // 手动改发数会撤掉旧报价，等待重新选择口径。
      onTextChanged: root.clearQuote()
    }
    Button {
      objectName: "ordinary42"
      Accessible.id: objectName
      text: "核对 42 mm · 每 1 发"
      onClicked: root.calculate(42)
    }
    Button {
      objectName: "ordinary17"
      Accessible.id: objectName
      text: "核对 17 mm · 每 10 发"
      onClicked: root.calculate(17)
    }
  }
  ResourceLine {
    objectName: "ordinaryQuote"
    visible: text.length > 0
    text: root.quote
  }
  ResourceLine {
    objectName: "ordinaryBuff"
    color: "#31435f"
    text: root.viewModel.exchangeBuffText
  }
  ResourceLine {
    color: "#526078"
    text: "按口径查本局全队剩余额度。需在己方基地、补给区、制高点或己方完全控制的前哨站实际激活兑换增益。"
  }
  Flow {
    visible: root.calibre > 0
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 8
    TextField {
      id: quota
      objectName: "ordinaryQuota"
      Accessible.id: objectName
      Accessible.name: placeholderText
      placeholderText: root.calibre + " mm 全队剩余额度（发）"
      inputMethodHints: Qt.ImhDigitsOnly
      onTextChanged: {
        root.refusal = ""
        root.confirmedContext = ""
      }
    }
    Button {
      objectName: "verifyOrdinaryField"
      Accessible.id: objectName
      text: "已核实增益点和额度"
      enabled: rounds.text.length > 0 && quota.text.length > 0 && !root.confirmedContext
      onClicked: {
        root.refusal = ""
        root.confirmedContext = root.viewModel.draftContext
      }
    }
    Button {
      objectName: "submitOrdinary"
      Accessible.id: objectName
      text: "确认兑换 " + root.calibre + " mm"
      enabled: !!root.confirmedContext
      onClicked: root.submit()
    }
  }
  ResourceLine {
    objectName: "ordinaryRefusal"
    visible: text.length > 0
    text: root.refusal
    color: "#8B3B0F"
  }
  ResourceLine {
    objectName: "ordinary17Progress"
    visible: !!root.viewModel.commandStates.exchange17mm
    text: "普通 17 mm · " + (root.viewModel.commandStates.exchange17mm?.text ?? "")
  }
  ResourceLine {
    objectName: "ordinary42Progress"
    visible: !!root.viewModel.commandStates.exchange42mm
    text: "普通 42 mm · " + (root.viewModel.commandStates.exchange42mm?.text ?? "")
  }
}
