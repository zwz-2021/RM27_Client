import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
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

  Connections {
    target: root.viewModel
    function onDraftContextChanged()
    {
      root.clearRespawn()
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

  AmmoExchange {
    viewModel: root.viewModel
    Layout.fillWidth: true
    Layout.minimumWidth: 0
  }
}
