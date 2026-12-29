import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"

SettingsSheet {
  id: root
  required property ClientViewModel viewModel
  required property string identity
  signal showMore()
  escapeEnabled: !fieldDetails.item?.escapeBusy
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
      labels: root.viewModel.infantrySeat ? shared.concat("本机增益", "性能与机关", "场地明细")
              : root.viewModel.heavySeat ? shared.concat("重装资源", "科技核心")
              : root.viewModel.commanderSeat ? shared.concat("场地明细") : shared
      onCurrentIndexChanged: root.viewport.contentY = 0
    }
    GlassButton {
      objectName: "moreReadings"
      visible: root.viewModel.heavySeat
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
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 5 && root.viewModel.infantrySeat
    visible: active
    sourceComponent: GridLayout {
      id: infantry
      readonly property bool matched: root.viewModel.sessionReading.identityReady === true
      columns: width >= 790 ? 2 : 1
      uniformCellWidths: true
      columnSpacing: 14
      rowSpacing: 14
      PerformancePanel {
        reading: infantry.matched ? root.viewModel.performanceReading : ({})
        robot: infantry.matched ? root.viewModel.staticReading : ({})
      }
      RunePanel { reading: infantry.matched ? root.viewModel.runeReading : ({}) }
    }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 4 && root.viewModel.heavySeat
    visible: active
    sourceComponent: HeavyResources { viewModel: root.viewModel }
  }
  Loader {
    Layout.fillWidth: true
    active: tabs.currentIndex === 5 && root.viewModel.heavySeat
    visible: active
    sourceComponent: TechCorePanel { viewModel: root.viewModel }
  }
  Loader {
    id: fieldDetails
    Layout.fillWidth: true
    active: (root.viewModel.infantrySeat && tabs.currentIndex === 6)
            || (root.viewModel.commanderSeat && tabs.currentIndex === 4)
    visible: active
    sourceComponent: FieldPage { viewModel: root.viewModel }
  }
}
