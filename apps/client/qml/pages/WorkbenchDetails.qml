import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"
import "../components/Theme.js" as Theme

SettingsSheet {
  id: root
  required property ClientViewModel viewModel
  required property string identity
  signal showMore()
  title: "工作台明细"
  subtitle: (viewModel.sessionReading.target ?? "") + "　·　" + identity

  RowLayout {
    Layout.fillWidth: true
    spacing: 12
    SheetTabs {
      id: tabs
      prefix: "readingTab"
      readonly property var shared: ["本机状态", "赛况与经济",
                                     root.viewModel.commanderSeat ? "受伤统计" : "受伤与复活", "通知与判罚"]
      labels: root.viewModel.infantrySeat ? shared.concat("本机增益") : shared
      onCurrentIndexChanged: root.viewport.contentY = 0
    }
    GlassButton {
      objectName: "moreReadings"
      text: "其他明细"
      implicitWidth: 133
      onClicked: root.showMore()
    }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 0
    visible: active
    sourceComponent: BasicReadings { viewModel: root.viewModel }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 1
    visible: active
    sourceComponent: MatchReadings { viewModel: root.viewModel }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 2
    visible: active
    sourceComponent: RespawnPanel { viewModel: root.viewModel }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 3
    visible: active
    sourceComponent: EventHistoryPanel { viewModel: root.viewModel }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 4 && root.viewModel.infantrySeat
    visible: active
    sourceComponent: BuffPanel { viewModel: root.viewModel }
  }
}
