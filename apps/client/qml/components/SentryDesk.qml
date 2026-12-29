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
  property var operation: null
  property bool switching: false
  signal showTask(string name)
  onTaskChanged: {
    if (task !== "sentryOrder")
      operation = null
    if (!task)
      switching = false
  }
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
    RowLayout {
      Layout.fillWidth: true
      Layout.topMargin: 2
      spacing: 8
      GlassButton {
        objectName: "openSentryOrders"
        Layout.fillWidth: true
        highlighted: root.sentry.interventionError === ""
        text: "赛中干预"
        onClicked: root.showTask("sentryActions")
      }
      GlassButton {
        objectName: "openSentryResults"
        Layout.fillWidth: true
        text: "干预结果 · " + (root.viewModel.sentryResultReading.count ?? "0")
        onClicked: root.showTask("sentryResults")
      }
    }
  }

  ColumnLayout {
    Layout.fillWidth: true
    visible: root.task === "sentryActions"
    spacing: 10
    RowLayout {
      Layout.fillWidth: true
      TaskText {
        text: "哨兵 " + (root.viewModel.draftField.sentryId ?? "—") + "  ·  干预"
        font.bold: true
      }
      GlassButton {
        objectName: "sentryCompareButton"
        text: "费用对照"
        onClicked: root.showTask("sentryFees")
      }
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: 8
      GlassButton {
        objectName: "sentrySupplyGroup"
        Layout.fillWidth: true
        selected: !root.switching
        text: "补给与复活"
        onClicked: root.switching = false
      }
      GlassButton {
        objectName: "sentrySwitchGroup"
        Layout.fillWidth: true
        selected: root.switching
        text: "切换姿态"
        onClicked: root.switching = true
      }
    }
    TaskText {
      visible: !!text
      text: root.sentry.interventionError ?? ""
      color: root.sentry.interventionError ? Theme.amber : Theme.muted
      font.pixelSize: 14
    }
    TaskText {
      text: root.switching ? root.viewModel.sentrySurcharge : root.viewModel.sentryStockText
      color: Theme.muted
      visible: !!text
      font.pixelSize: 14
    }
    GridLayout {
      Layout.fillWidth: true
      // 姿态按指令表先普通后强化，宽度足够时把同一目标排在一行。
      flow: GridLayout.TopToBottom
      rows: root.switching && root.width >= 225 ? 3 : -1
      rowSpacing: 8
      columnSpacing: 8
      Repeater {
        model: root.viewModel.sentryCommands.filter(entry => entry.posture === root.switching)
        delegate: GlassButton {
          required property var modelData
          objectName: "sentryOrder" + modelData.id
          Layout.fillWidth: true
          Layout.preferredWidth: 1
          Layout.minimumWidth: 0
          text: root.switching ? modelData.label.replace(/姿态$/, "") : modelData.label
          onClicked: {
            root.operation = modelData
            root.showTask("sentryOrder")
          }
        }
      }
    }
    GlassButton { Layout.fillWidth: true; text: "返回哨兵"; onClicked: root.showTask("") }
  }

  Loader {
    Layout.fillWidth: true
    active: root.task === "sentryFees"
    visible: active
    sourceComponent: SentryFees {
      viewModel: root.viewModel
      onBack: root.showTask("sentryActions")
    }
  }

  Loader {
    Layout.fillWidth: true
    active: root.task === "sentryOrder" && !!root.operation
    visible: active
    sourceComponent: SentryIntervention {
      viewModel: root.viewModel
      operation: root.operation ?? ({})
      onBack: root.showTask("")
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
