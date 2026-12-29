import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"

ScrollView {
  id: root
  objectName: "overviewPage"
  required property ClientViewModel viewModel
  required property QtObject simulationVideo
  property QtObject controller: null
  contentWidth: availableWidth
  clip: true
  component Notice: Label {
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    visible: text.length > 0
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
  }

  // 不适用的面板卸载，草稿也随之失效。
  component SeatPanel: Loader {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    visible: active
  }

  ColumnLayout {
    width: root.availableWidth
    spacing: 16

    InfoCard {
      Layout.fillWidth: true
      heading: root.viewModel.sourceText
      value: root.viewModel.connectionText
      valueObjectName: "connectionValue"
      description: root.viewModel.connectionDetail
    }

    SessionControls {
      Layout.fillWidth: true
      viewModel: root.viewModel
      controllerForwarding: root.controller !== null && root.controller.forwarding
      onShowBuffs: buffs.showReadings()
    }

    SeatPanel {
      active: root.viewModel.heavySeat && root.viewModel.draftContext.length > 0
      sourceComponent: AssemblyActions { viewModel: root.viewModel }
    }

    Notice {
      objectName: "operatorByteSummary"
      visible: root.viewModel.heavySeat || root.viewModel.commanderSeat
      text: "自定义下行 · " + root.viewModel.customByteSummary
      color: "#334155"
    }

    SeatPanel {
      active: root.viewModel.heavySeat && root.viewModel.draftContext.length > 0
      sourceComponent: HeavyResources { viewModel: root.viewModel }
    }

    Notice {
      objectName: "diagnosticLabel"
      text: root.viewModel.diagnosticText
      color: "#b42318"
      wrapMode: Text.WrapAnywhere
    }

    BuffPanel {
      id: buffs
      Layout.fillWidth: true
      visible: root.viewModel.infantrySeat
      rows: root.viewModel.buffRows
      viewport: root.contentItem
    }

    SeatPanel {
      active: root.viewModel.techCoreReading.freshness !== undefined
      sourceComponent: TechCorePanel {
        reading: root.viewModel.techCoreReading
        command: root.viewModel.commandStates.assembly ?? ({})
      }
    }

    SeatPanel {
      active: root.viewModel.heavySeat && root.viewModel.draftContext.length > 0
      sourceComponent: AssemblyProtectionReview { viewModel: root.viewModel }
    }

    SeatPanel {
      active: root.viewModel.heavySeat && root.viewModel.draftContext.length > 0
      sourceComponent: AssemblyTimingReview { viewModel: root.viewModel }
    }

    SeatPanel {
      active: root.viewModel.runeReading.freshness !== undefined
      sourceComponent: RunePanel { reading: root.viewModel.runeReading }
    }

    SeatPanel {
      active: root.viewModel.performanceReading.freshness !== undefined
      sourceComponent: PerformancePanel { reading: root.viewModel.performanceReading }
    }

    GridLayout {
      Layout.fillWidth: true
      visible: root.viewModel.preview
      columns: root.availableWidth >= 900 ? 2 : 1
      columnSpacing: 16
      rowSpacing: 16
      InfoCard {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        heading: "演示心跳序号"
        value: root.viewModel.sequenceText
        description: "用于确认内置预览到界面的更新链路。"
      }
      InfoCard {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        heading: "本次预览运行时间"
        value: root.viewModel.elapsedText
        description: "停止后清空，再次启动从零计时。"
      }
    }
  }
}
