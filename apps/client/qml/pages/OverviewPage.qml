import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"

ScrollView {
  id: root
  objectName: "overviewPage"
  required property ClientViewModel viewModel
  readonly property bool showBusinessAction: viewModel.infantrySeat || viewModel.heavySeat || viewModel.commanderSeat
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
      showBusinessAction: root.showBusinessAction
      editingMark: markEditor.editing
      onToggleMark: markEditor.editing = !markEditor.editing
      onShowBuffs: buffs.showReadings()
    }

    SeatPanel {
      active: root.viewModel.heavySeat && root.viewModel.draftContext.length > 0
      sourceComponent: AssemblyActions { viewModel: root.viewModel }
    }

    SeatPanel {
      active: root.viewModel.commanderSeat
      sourceComponent: SentryModeControl { viewModel: root.viewModel }
    }

    SeatPanel {
      active: root.controller !== null && root.viewModel.heavySeat
      sourceComponent: ControllerPanel {
        monitor: root.controller
        sessionActive: root.viewModel.active
      }
    }

    Notice {
      objectName: "groundHeat"
      text: root.viewModel.groundHeatText
    }

    Notice {
      objectName: "operatorByteSummary"
      visible: root.viewModel.heavySeat || root.viewModel.commanderSeat
      text: "自定义下行 · " + root.viewModel.customByteSummary
      color: "#334155"
    }

    Notice {
      objectName: "operatorPenaltyNotice"
      text: root.viewModel.operatorPenaltyNotice
      color: "#8B3B0F"
    }

    Loader {
      Layout.fillWidth: true
      Layout.preferredHeight: Math.min(root.availableWidth * 9 / 16, root.height * 0.52)
      active: root.simulationVideo !== null && root.viewModel.videoReception
      visible: active
      sourceComponent: SimulationVideoPreview {
        simulationVideo: root.simulationVideo
        sourceLabel: (root.viewModel.commanderSeat ? "指挥席收到的图传 · " : "")
                     + root.simulationVideo.sourceLabel
      }
    }

    Notice {
      objectName: "videoLogistics"
      text: root.viewModel.videoLogisticsText
      visible: root.simulationVideo !== null && text.length > 0
      color: "#526078"
    }

    SeatPanel {
      active: root.viewModel.heavySeat && root.viewModel.draftContext.length > 0
      sourceComponent: HeavyResources { viewModel: root.viewModel }
    }

    SeatPanel {
      id: sentryFees
      active: root.viewModel.commanderSeat && root.viewModel.sentrySurcharge.length > 0
      sourceComponent: SentryFees { viewModel: root.viewModel }
    }

    SeatPanel {
      id: markEditor
      property bool editing: false
      active: editing && root.viewModel.commanderSeat && root.viewModel.draftContext.length > 0
      sourceComponent: MapClickDraft { viewModel: root.viewModel }
      Connections {
        target: root.viewModel
        // 失焦、断线、身份或局次变化都会作废本次草稿。卸载后不保留任何待发输入。
        function onDraftContextChanged()
        {
          markEditor.editing = false
        }
      }
    }

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview && root.viewModel.infantrySeat
      padding: 20
      StatusSummary {
        anchors.fill: parent
        key: "penalty"
        heading: "最近一次判罚"
        status: root.viewModel.penaltyStatusText
        summary: root.viewModel.penaltySummary
      }
    }

    ReceiverEditor {
      Layout.fillWidth: true
      viewModel: root.viewModel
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

    Notice {
      objectName: "operatorEventHistory"
      visible: root.viewModel.operatorEventHistory.length > 0
      text: "本局比赛通知（最近 5 条，旧到新）\n" + root.viewModel.operatorEventHistory
      color: "#29486b"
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

    SeatPanel {
      active: root.viewModel.sentryReading.freshness !== undefined
      sourceComponent: SentryPanel {
        reading: root.viewModel.sentryReading
        effectText: root.viewModel.sentryEffectText
      }
    }

    Notice {
      objectName: "sentryPositionLabel"
      text: root.viewModel.sentryPositionText
      color: "#31435f"
    }

    SeatPanel {
      active: root.viewModel.dartReading.freshness !== undefined
      sourceComponent: DartPanel { reading: root.viewModel.dartReading }
    }

    SeatPanel {
      active: root.viewModel.commanderSeat && root.viewModel.draftContext.length > 0
      sourceComponent: DartCheck { viewModel: root.viewModel }
    }

    SeatPanel {
      active: root.viewModel.sentryResultReading.freshness !== undefined
      sourceComponent: SentryResultPanel { reading: root.viewModel.sentryResultReading }
    }

    BasicReadings {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      viewModel: root.viewModel
    }

    ModuleStatusPanel {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      status: root.viewModel.moduleStatusText
      rows: root.viewModel.moduleRows
      summary: root.viewModel.moduleSummary
    }

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      padding: 20
      StatusSummary {
        anchors.fill: parent
        key: "injury"
        heading: "一次存活受伤统计"
        status: root.viewModel.injuryStatusText
        summary: root.viewModel.injurySummary
      }
    }

    RespawnPanel {
      Layout.fillWidth: true
      visible: !root.viewModel.preview && (root.viewModel.infantrySeat || root.viewModel.heavySeat)
      viewModel: root.viewModel
    }

    Notice {
      objectName: "baseDefenseCheck"
      text: root.viewModel.baseDefenseText
    }

    InfoCard {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      heading: "全局单位与累计数据"
      description: root.viewModel.unitsSummary
      descriptionObjectName: "unitsSummary"
    }

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview && root.viewModel.infantrySeat
      padding: 20
      StatusSummary {
        anchors.fill: parent
        key: "mechanism"
        heading: "全局特殊机制"
        status: root.viewModel.mechanismStatusText
        summary: root.viewModel.mechanismSummary
      }
    }

    EventHistoryPanel {
      Layout.fillWidth: true
      visible: !root.viewModel.preview && root.viewModel.infantrySeat
      viewModel: root.viewModel
    }

    TopicStatusPanel {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      rows: root.viewModel.visibleTopicRows
      showVideoHint: root.viewModel.infantrySeat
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
