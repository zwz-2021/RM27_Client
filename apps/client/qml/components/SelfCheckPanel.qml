import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

SettingsSheet {
  id: root
  required property ClientViewModel viewModel
  required property QtObject indicators
  readonly property var checks: viewModel.selfCheckRows
  readonly property var moduleCheck: checks.find(row => row.id === "modules")
  title: "接收自检"
  subtitle: (viewModel.commanderSeat ? "指挥席" : viewModel.heavySeat ? "重装席" : "步兵席")
            + "　·　" + viewModel.configuredRobotId

  function ink(state) {
    if (state === "ready")
      return Theme.aqua
    if (state === "unverified" || state === "not_applicable" || state === "stopped")
      return Theme.muted
    return state === "reported" ? Theme.white : Theme.amber
  }

  SheetTabs {
    id: tabs
    prefix: "selfCheckTab"
    labels: ["接收链路", "机器人模块", "现场核验", "逐项订阅"].concat(
              root.viewModel.videoReception ? ["图传诊断"] : [])
    onCurrentIndexChanged: root.viewport.contentY = 0
  }
  TaskText {
    objectName: "selfCheckSummary"
    visible: tabs.currentIndex < 3
    text: root.viewModel.selfCheckSummary
    color: Theme.muted
    font.pixelSize: 14
  }

  ColumnLayout {
    visible: tabs.currentIndex === 0 || tabs.currentIndex === 2
    Layout.fillWidth: true
    spacing: 2
    Repeater {
      model: root.checks.filter(row => !row.id.startsWith("module_")
                               && (tabs.currentIndex === 2) === (row.state === "unverified"))
      delegate: Rectangle {
        id: line
        required property var modelData
        Layout.fillWidth: true
        implicitHeight: Math.max(45, detail.implicitHeight + 16)
        color: modelData.state === "error" ? "#42a06817" : "#39050b10"
        RowLayout {
          id: detail
          x: 14
          width: parent.width - 28
          anchors.verticalCenter: parent.verticalCenter
          spacing: 14
          TaskText {
            text: line.modelData.label
            Layout.preferredWidth: 133
            Layout.fillWidth: false
            font.bold: true
          }
          TaskText {
            text: line.modelData.stateText
            color: root.ink(line.modelData.state)
            Layout.preferredWidth: 74
            Layout.fillWidth: false
          }
          TaskText {
            objectName: "selfcheck_" + line.modelData.id
            Accessible.name: line.modelData.text
            text: line.modelData.reason
            color: Theme.muted
          }
        }
      }
    }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 3
    visible: active
    sourceComponent: TopicStatusPanel { indicators: root.indicators }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 4 && root.viewModel.videoReception
    visible: active
    sourceComponent: VideoDiagnostics {
      viewModel: root.viewModel
      indicators: root.indicators
    }
  }
  ModuleStatusPanel {
    visible: tabs.currentIndex === 1
    viewModel: root.viewModel
    moduleCheck: root.moduleCheck
  }
}
