import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property var ammoOrder: null
  property string ammoError: ""

  function clearAmmo()
  {
    ammoOrder = null
    ammoError = ""
    quota.clear()
  }

  function reviewAmmo(calibreMm)
  {
    const review = viewModel.reviewRemoteAmmo(calibreMm, quota.text)
    ammoOrder = review.error ? null : review
    ammoError = review.error || ""
  }

  function sendAmmo()
  {
    // 提交时复核当次口径和输入，下一笔须重新查全队额度。
    const order = ammoOrder
    clearAmmo()
    if (order) {
      ammoError = viewModel.requestRemoteAmmo(order.context, order.calibreMm, order.teamRoundsLeft)
    }
  }

  onVisibleChanged: if (!visible) clearAmmo()
  Connections {
    target: root.viewModel

    function onDraftContextChanged()
    {
      root.clearAmmo()
    }

    function onRemoteAmmoChanged()
    {
      root.ammoOrder = null
    }

    function onHeavyBalanceChanged()
    {
      root.ammoOrder = null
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

  ResourceLine {
    objectName: "heavyRemoteAmmo"
    text: "远程补弹 · " + root.viewModel.remoteAmmoText
  }
  Flow {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 8
    TextField {
      id: quota
      objectName: "remoteTeamRounds"
      Accessible.id: objectName
      Accessible.name: placeholderText
      placeholderText: "本口径全队剩余额度（发）"
      inputMethodHints: Qt.ImhDigitsOnly
      onTextChanged: {
        root.ammoOrder = null
        root.ammoError = ""
      }
    }
    Button {
      objectName: "reviewRemote17"
      Accessible.id: objectName
      text: "核对远程 17 mm"
      onClicked: root.reviewAmmo(17)
    }
    Button {
      objectName: "reviewRemote42"
      Accessible.id: objectName
      text: "核对远程 42 mm"
      onClicked: root.reviewAmmo(42)
    }
    Button {
      objectName: "submitRemoteAmmo"
      Accessible.id: objectName
      enabled: !!root.ammoOrder
      text: root.ammoOrder
            ? "确认 " + root.ammoOrder.calibreMm + " mm · " + root.ammoOrder.rounds
              + " 发 · " + root.ammoOrder.coins + " 金币"
            : "确认远程补弹"
      onClicked: root.sendAmmo()
    }
  }
  ResourceLine {
    objectName: "remoteAmmoRefusal"
    visible: text.length > 0
    color: "#8B3B0F"
    text: root.ammoError
  }
  ResourceLine {
    objectName: "remote17Progress"
    visible: !!root.viewModel.commandStates.remoteAmmo17mm
    text: "远程 17 mm · " + (root.viewModel.commandStates.remoteAmmo17mm?.text ?? "")
  }
  ResourceLine {
    objectName: "remote42Progress"
    visible: !!root.viewModel.commandStates.remoteAmmo42mm
    text: "远程 42 mm · " + (root.viewModel.commandStates.remoteAmmo42mm?.text ?? "")
  }
  ResourceLine {
    objectName: "heavyRemoteHeal"
    text: "远程回血 · " + root.viewModel.remoteHealText
  }
}
