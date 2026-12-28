import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  // calibre 只记录上次选择的毫米口径，0 表示尚未核对。界面不据报价判断授权。
  property int calibre: 0
  property string quote: ""
  readonly property var offer: viewModel.respawnOffer
  property var approval: null
  property string refusal: ""

  function clearRespawn()
  {
    approval = null
    refusal = ""
  }

  function submitRespawn()
  {
    const choice = approval
    clearRespawn()
    if (choice) {
      refusal = viewModel.requestRespawn(choice.context, choice.key, choice.price)
    }
  }

  onOfferChanged: clearRespawn()
  onVisibleChanged: if (!visible) clearRespawn()

  function calculate(calibreMm)
  {
    calibre = calibreMm
    quote = calibreMm > 0 ? viewModel.checkAmmoExchange(calibreMm, rounds.text) : ""
  }

  function clearQuote()
  {
    calibre = 0
    quote = ""
  }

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
      root.clearRespawn()
      rounds.clear()
      root.clearQuote()
    }
  }

  component ResourceLine: Label {
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
  }

  Label {
    text: "资源核对  ·  当前金币 " + root.viewModel.heavyBalance
    color: "#29486b"
    font.weight: Font.DemiBold
    Layout.fillWidth: true
    wrapMode: Text.Wrap
  }
  ResourceLine {
    objectName: "heavyPosition"
    Accessible.name: text
    text: root.viewModel.heavyPositionText
  }
  ResourceLine {
    objectName: "heavyBuffs"
    Accessible.name: text
    text: root.viewModel.heavyBuffText
    visible: text.length > 0
    textFormat: Text.PlainText
  }
  ResourceLine {
    objectName: "heavyLauncherCondition"
    Accessible.name: text
    text: root.viewModel.launcherCondition
  }
  ResourceLine {
    objectName: "heavyFreeRespawn"
    text: "免费复活 · " + root.viewModel.freeRespawnText
  }
  ResourceLine {
    objectName: "heavyPaidRespawn"
    text: "付费复活 · " + root.viewModel.paidRespawnText
  }
  RowLayout {
    visible: !!root.offer.key
    Layout.fillWidth: true
    Button {
      objectName: "reviewRespawn"
      Accessible.id: objectName
      text: root.offer.title ? "核对" + root.offer.title : ""
      enabled: !root.offer.error && !root.approval
      onClicked: {
        root.refusal = ""
        root.approval = {context: root.viewModel.draftContext, key: root.offer.key, price: root.offer.price}
      }
    }
    Button {
      objectName: "confirmRespawn"
      Accessible.id: objectName
      text: "确认复活"
      enabled: !!root.approval
      onClicked: root.submitRespawn()
    }
    ResourceLine {
      text: root.offer.error || ""
    }
  }
  ResourceLine {
    objectName: "respawnRefusal"
    visible: text.length > 0
    text: root.refusal
    color: "#8B3B0F"
  }
  ResourceLine {
    objectName: "freeRespawnProgress"
    Accessible.name: text
    visible: text.length > 0
    text: root.viewModel.commandStates.confirmRespawn?.text ?? ""
  }
  ResourceLine {
    objectName: "paidRespawnProgress"
    Accessible.name: text
    visible: text.length > 0
    text: root.viewModel.commandStates.immediateRespawn?.text ?? ""
  }
  ResourceLine {
    objectName: "heavyRemoteAmmo"
    text: "远程补弹 · " + root.viewModel.remoteAmmoText
  }
  ResourceLine {
    objectName: "heavyRemoteHeal"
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
    Accessible.name: text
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
