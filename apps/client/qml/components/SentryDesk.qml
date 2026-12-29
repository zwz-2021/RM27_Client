import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property string task
  readonly property var sentry: viewModel.sentryReading
  readonly property var mode: sentry.modeReport
  signal showTask(string name)
  spacing: 9

  ColumnLayout {
    visible: !root.task
    Layout.fillWidth: true
    spacing: 6
    TaskValue { caption: "己方哨兵"; value: String(root.viewModel.draftField.sentryId ?? "—") }
    TaskValue {
      caption: "实收方式"
      value: root.mode?.text ?? "等待方式同步"
      ink: root.mode?.comparableMode ? Theme.white : Theme.muted
    }
    TaskValue {
      caption: "当前姿态"
      value: root.sentry.hasReport ? root.sentry.posture : root.sentry.freshness || "等待同步"
      ink: root.sentry.attention ? Theme.amber : Theme.white
    }
    TaskValue { caption: "强化 / 弱化"; value: (root.sentry.powered ?? "—") + " / " + (root.sentry.weakened ?? "—") }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
    TaskValue {
      caption: "方式选择"
      value: root.sentry.selectionWindow ?? "时段未知"
      ink: Theme.muted
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: 8
      GlassButton {
        objectName: "openSentryMode"
        Layout.fillWidth: true
        text: root.sentry.modeSelectionError ? "方式与回执" : "选择方式"
        highlighted: root.sentry.modeSelectionError === ""
        onClicked: root.showTask("sentryMode")
      }
      GlassButton {
        objectName: "openSentryPosture"
        Layout.fillWidth: true
        text: "姿态详情"
        onClicked: root.showTask("posture")
      }
    }
    GlassButton {
      objectName: "openSentryResults"
      Layout.fillWidth: true
      Layout.topMargin: 2
      text: "干预结果  ·  " + (root.viewModel.sentryResultReading.count ?? "0")
      onClicked: root.showTask("sentryResults")
    }
  }

  Loader {
    Layout.fillWidth: true
    active: root.task === "sentryResults"
    visible: active
    sourceComponent: SentryResultPanel {
      viewModel: root.viewModel
      onBack: root.showTask("")
    }
  }

  Loader {
    Layout.fillWidth: true
    active: root.task === "posture"
    visible: active
    sourceComponent: SentryPanel {
      viewModel: root.viewModel
      onBack: root.showTask("")
    }
  }

  Loader {
    Layout.fillWidth: true
    active: root.task === "sentryMode"
    visible: active
    sourceComponent: SentryModeControl {
      viewModel: root.viewModel
      onBack: root.showTask("")
    }
  }
}
