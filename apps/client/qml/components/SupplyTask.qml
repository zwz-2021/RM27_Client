import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var sample: viewModel.dynamicReading
  readonly property bool current: sample.currentLife === true
  readonly property var commands: viewModel.commandStates
  property string page: ""
  Layout.fillWidth: true
  spacing: 8

  TaskValue { caption: "剩余金币"; value: root.viewModel.heavyBalance; ink: Theme.amber }
  TaskValue {
    caption: "本机血量"
    value: (root.current ? root.sample.currentHealth ?? "—" : "—")
           + " / " + (root.viewModel.staticReading.maxHealth ?? "—")
  }
  TaskValue {
    caption: "允许发弹量"
    value: root.current && root.sample.remainingAmmo !== undefined ? root.sample.remainingAmmo + " 发" : "待同步"
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  ColumnLayout {
    Layout.fillWidth: true
    visible: !root.page
    spacing: 8
    TaskText {
      text: "补给区检卡未同步  ·  普通兑换须核实增益点"
      color: Theme.aqua
      font.pixelSize: 14
    }
    GlassButton {
      objectName: "ordinarySupply"
      Layout.fillWidth: true
      text: "普通兑换   ·   17 / 42 mm"
      onClicked: root.page = "ordinary"
    }
    Repeater {
      model: ["exchange17mm", "exchange42mm"]
      delegate: CommandReceipt {
        required property string modelData
        command: root.commands[modelData]
        actionText: "普通兑换  ·  " + (modelData === "exchange17mm" ? "17" : "42") + " mm"
      }
    }
  }
  Loader {
    Layout.fillWidth: true
    visible: active
    active: root.page === "ordinary"
    sourceComponent: AmmoExchange {
      viewModel: root.viewModel
      onFinished: root.page = ""
    }
  }
}
