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
    spacing: 8
    TaskValue { caption: "己方哨兵"; value: String(root.viewModel.draftField.sentryId ?? "—") }
    TaskValue {
      caption: "实收方式"
      value: root.mode?.text ?? "等待方式同步"
      ink: root.mode?.comparableMode ? Theme.white : Theme.muted
    }
    TaskValue { caption: "当前姿态"; value: root.sentry.posture ?? "等待同步" }
    TaskValue { caption: "强化 / 弱化"; value: (root.sentry.powered ?? "—") + " / " + (root.sentry.weakened ?? "—") }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
    TaskText {
      text: root.sentry.modeSelectionError || root.sentry.selectionWindow || "等待本席身份"
      color: Theme.muted
      font.pixelSize: 14
    }
    GlassButton {
      objectName: "openSentryMode"
      Layout.fillWidth: true
      text: root.sentry.modeSelectionError ? "控制方式与回执" : "选择控制方式"
      highlighted: root.sentry.modeSelectionError === ""
      onClicked: root.showTask("sentryMode")
    }
    TaskText {
      text: root.viewModel.sentryPositionText
      color: Theme.muted
      font.pixelSize: 14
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
