import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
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
    text: "返回图传，按 B 查看补给与回执。战亡且待复活时按 R 核对复活。"
  }
}
