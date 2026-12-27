import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property int calibre: 0
  property string quote: ""

  function calculate(mm) {
    calibre = mm
    quote = mm ? viewModel.checkAmmoExchange(mm, rounds.text) : ""
  }

  Connections {
    target: root.viewModel
    function onHeavyBalanceChanged() { root.calculate(root.calibre) }
    function onDraftContextChanged() {
      rounds.clear()
      root.calculate(0)
    }
  }

  Label {
    text: "资源核对  ·  当前金币 " + root.viewModel.heavyBalance + "  ·  仅本地，不发送"
    color: "#29486b"
    font.weight: Font.DemiBold
    Layout.fillWidth: true
    wrapMode: Text.Wrap
  }
  Label {
    objectName: "heavyPosition"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    text: root.viewModel.heavyPositionText
  }
  Label {
    objectName: "heavyBuffs"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    text: root.viewModel.heavyBuffText
    visible: text.length > 0
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
  }
  Label {
    objectName: "heavyLauncherCondition"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    text: root.viewModel.launcherCondition
  }
  Label {
    objectName: "heavyFreeRespawn"
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    text: "免费复活 · " + root.viewModel.freeRespawnText
  }
  Label {
    objectName: "heavyPaidRespawn"
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    text: "付费复活 · " + root.viewModel.paidRespawnText
  }
  Label {
    objectName: "heavyRemoteAmmo"
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    text: "远程补弹 · " + root.viewModel.remoteAmmoText
  }
  Label {
    objectName: "heavyRemoteHeal"
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    text: "远程回血 · " + root.viewModel.remoteHealText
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
      onTextChanged: root.calculate(0)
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
  Label {
    objectName: "ordinaryQuote"
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    visible: text.length > 0
    text: root.quote
    wrapMode: Text.Wrap
  }
  Label {
    objectName: "ordinaryBuff"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    color: "#31435f"
    text: root.viewModel.exchangeBuffText
  }
  Label {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    color: "#526078"
    text: "需激活允许兑换的增益点。增益值不能用来推算全队剩余额度。场地资格和可用口径待确认。"
  }
}
