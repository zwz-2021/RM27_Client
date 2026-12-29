import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property string task
  readonly property var reading: viewModel.dartReading
  readonly property var targetRequest: viewModel.commandStates.dartTarget
  readonly property bool details: task === "dartDetails"
  readonly property bool configured: viewModel.operationPermissions.some(entry =>
    entry.configured && ["dartTarget", "dartGate", "dartLaunch"].includes(entry.key))
  signal showTask(string name)
  spacing: 9

  DartPanel {
    Layout.fillWidth: true
    reading: root.reading
    showOpportunities: root.task !== "dartTarget"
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
        Layout.fillWidth: true
        text: "选目标"
        onClicked: root.showTask("dartTarget")
      }
      GlassButton {
        objectName: "openDartDetails"
        Layout.fillWidth: true
        text: "窗口与事件"
        onClicked: root.showTask("dartDetails")
      }
    }
    GlassButton {
      objectName: "reviewDartTarget"
      Layout.fillWidth: true
      visible: !!root.targetRequest
      text: "目标回执"
      onClicked: root.showTask("dartTargetReceipt")
    }
  }

  Loader {
    Layout.fillWidth: true
    active: root.task === "dartTarget"
    visible: active
    sourceComponent: DartTarget {
      viewModel: root.viewModel
      onSubmitted: root.showTask("dartTargetReceipt")
      onBack: root.showTask("")
    }
  }
  ColumnLayout {
    Layout.fillWidth: true
    visible: root.task === "dartTargetReceipt"
    spacing: 10
    CommandReceipt {
      command: root.targetRequest
      actionText: "目标  ·  " + (root.viewModel.dartTargets[(root.targetRequest?.commandId ?? 0) - 1] ?? "—")
    }
    TaskText {
      text: "实收目标独立更新。相符不能证明由本机触发。"
      color: Theme.muted
      font.pixelSize: 14
    }
    GlassButton {
      objectName: "backFromDartReceipt"
      Layout.fillWidth: true
      text: "返回飞镖"
      onClicked: root.showTask("")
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
