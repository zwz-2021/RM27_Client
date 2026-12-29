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
  readonly property var actions: ({
    exchange17mm: "普通兑换  ·  17 mm",
    exchange42mm: "普通兑换  ·  42 mm",
    remoteAmmo17mm: "远程补弹  ·  17 mm",
    remoteAmmo42mm: "远程补弹  ·  42 mm",
    remoteHeal: "远程回血"
  })
  // 本机请求号递增，最近一笔优先。每项仍可独立查传输和实收。
  readonly property var receipts: Object.keys(actions).filter(key => !!commands[key]?.requestId)
    .sort((a, b) => Number(commands[b].requestId) - Number(commands[a].requestId))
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
    GlassButton {
      objectName: "remoteAmmoSupply"
      Layout.fillWidth: true
      text: "远程补弹   ·   17 / 42 mm"
      onClicked: root.page = "ammo"
    }
    GlassButton {
      objectName: "remoteHealSupply"
      Layout.fillWidth: true
      text: "远程回血"
      onClicked: root.page = "heal"
    }
    Repeater {
      model: root.receipts
      delegate: CommandReceipt {
        required property string modelData
        command: root.commands[modelData]
        actionText: root.actions[modelData]
      }
    }
  }
  TaskValue {
    visible: root.page === "ammo" || root.page === "heal"
    caption: "脱战状态"
    value: !root.current || root.sample.isOutOfCombat === undefined ? "未提供"
           : root.sample.isOutOfCombat ? "已脱战" : "未脱战"
    ink: root.current && root.sample.isOutOfCombat === true ? Theme.aqua : Theme.amber
  }
  Loader {
    Layout.fillWidth: true
    visible: active
    active: root.page === "heal"
    sourceComponent: RemoteHeal {
      viewModel: root.viewModel
      onFinished: root.page = ""
    }
  }
  Loader {
    Layout.fillWidth: true
    visible: active
    active: root.page === "ammo"
    sourceComponent: RemoteAmmo {
      viewModel: root.viewModel
      onFinished: root.page = ""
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
