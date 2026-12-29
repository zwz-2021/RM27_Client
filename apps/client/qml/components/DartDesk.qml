import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property string task
  readonly property var reading: viewModel.dartReading
  property string receiptKey: "dartTarget"
  readonly property bool details: task === "dartDetails"
  readonly property bool configured: viewModel.operationPermissions.some(entry =>
    entry.configured && ["dartTarget", "dartGate", "dartLaunch"].includes(entry.key))
  signal showTask(string name)
  spacing: 9

  function showReceipt(key) {
    receiptKey = key
    showTask("dartReceipt")
  }

  DartPanel {
    Layout.fillWidth: true
    reading: root.reading
    showOpportunities: root.task !== "dartTarget" && root.task !== "dartLaunch"
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  ColumnLayout {
    Layout.fillWidth: true
    visible: !root.task
    spacing: 8
    TaskText {
      text: root.configured ? "选目标、开闸与发射需分别核对。" : "本机未登记飞镖操作许可。"
      color: Theme.muted
      font.pixelSize: 14
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: 8
      GlassButton {
        objectName: "openDartTarget"
        Layout.minimumWidth: 0
        Layout.preferredWidth: 1
        Layout.fillWidth: true
        text: root.width >= 225 ? "选目标" : "目标"
        onClicked: root.showTask("dartTarget")
      }
      GlassButton {
        objectName: "openDartGate"
        Layout.minimumWidth: 0
        Layout.preferredWidth: 1
        Layout.fillWidth: true
        text: root.width >= 225 ? "申请开闸" : "开闸"
        onClicked: root.showTask("dartGate")
      }
      GlassButton {
        objectName: "openDartLaunch"
        Layout.minimumWidth: 0
        Layout.preferredWidth: 1
        Layout.fillWidth: true
        text: root.width >= 225 ? "单次发射" : "单发"
        onClicked: root.showTask("dartLaunch")
      }
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: 8
      GlassButton {
        objectName: "openDartDetails"
        Layout.fillWidth: true
        text: "窗口与事件"
        onClicked: root.showTask("dartDetails")
      }
      GlassButton {
        objectName: "openDartReceipts"
        Layout.fillWidth: true
        text: "本机回执"
        onClicked: root.showTask("dartReceipt")
      }
    }
  }

  Loader {
    Layout.fillWidth: true
    active: root.task === "dartTarget"
    visible: active
    sourceComponent: DartTarget {
      viewModel: root.viewModel
      onSubmitted: root.showReceipt("dartTarget")
      onBack: root.showTask("")
    }
  }
  Loader {
    Layout.fillWidth: true
    active: root.task === "dartGate"
    visible: active
    sourceComponent: DartGateControl {
      viewModel: root.viewModel
      onSubmitted: root.showReceipt("dartGate")
      onBack: root.showTask("")
    }
  }
  Loader {
    Layout.fillWidth: true
    active: root.task === "dartLaunch"
    visible: active
    sourceComponent: DartLaunchControl {
      viewModel: root.viewModel
      onSubmitted: root.showReceipt("dartLaunch")
      onBack: root.showTask("")
    }
  }
  Loader {
    Layout.fillWidth: true
    active: root.task === "dartReceipt"
    visible: active
    sourceComponent: DartReceipts {
      viewModel: root.viewModel
      initialKey: root.receiptKey
      onBack: root.showTask("")
    }
  }

  ColumnLayout {
    Layout.fillWidth: true
    visible: root.details
    spacing: 10
    TaskValue {
      caption: "飞镖同步"
      value: root.reading.freshness || "等待同步"
      ink: root.reading.attention ? Theme.amber : Theme.aqua
    }
    TaskText { text: root.viewModel.dartLimitsText || "等待条件同步。" }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
    TaskText {
      objectName: "dartNotices"
      text: root.viewModel.dartNotices || "本局尚无飞镖事件。"
      color: Theme.muted
      font.pixelSize: 14
    }
    GlassButton {
      objectName: "backFromDartDetails"
      Layout.fillWidth: true
      text: "返回飞镖"
      onClicked: root.showTask("")
    }
  }
}
