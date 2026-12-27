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
  contentWidth: availableWidth
  clip: true

  Shortcut {
    sequence: "F6"
    context: Qt.WindowShortcut
    enabled: root.visible && root.showBusinessAction
    autoRepeat: false
    onActivated: root.viewModel.requestBusinessAction()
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

    RowLayout {
      Layout.fillWidth: true
      spacing: 12
      Button {
        objectName: "startButton"
        text: "启动数据源"
        enabled: root.viewModel.canStart
        onClicked: root.viewModel.start()
      }
      Button {
        objectName: "stopButton"
        text: "停止"
        enabled: root.viewModel.active
        onClicked: root.viewModel.stop()
      }
      Button {
        objectName: "competitionActionButton"
        text: "赛事操作 (F6)"
        visible: root.showBusinessAction
        onClicked: root.viewModel.requestBusinessAction()
      }
      Button {
        objectName: "markDraftButton"
        Accessible.id: objectName
        visible: root.viewModel.commanderSeat
        enabled: root.viewModel.draftContext.length > 0
        text: markEditor.editing ? "收起并清空标记" : "标记草稿"
        onClicked: markEditor.editing = !markEditor.editing
      }
      Label {
        objectName: "heavyControlLabel"
        Accessible.id: objectName
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        visible: root.viewModel.heavySeat
        text: "重装控制 · " + root.viewModel.heavyControlText
        color: "#29486b"
        wrapMode: Text.Wrap
      }
      Label {
        Layout.fillWidth: true
        visible: !root.viewModel.heavySeat
        text: root.viewModel.preview
          ? "内置心跳仅用于界面预览。"
          : root.viewModel.commanderSeat
            ? root.viewModel.videoReception
              ? "指挥席按空中编号接入，模拟图传不代表实际机位。赛事操作尚未开放。"
              : "指挥席按空中编号接入。图传和赛事操作尚未开放。"
            : "订阅就绪后仍需等待数据。请留意各项接收状态。"
        color: "#526078"
        wrapMode: Text.Wrap
      }
    }

    Label {
      Layout.fillWidth: true
      objectName: "actionFeedbackLabel"
      text: root.viewModel.actionFeedback
      visible: root.showBusinessAction && text.length > 0
      wrapMode: Text.Wrap
    }

    Label {
      objectName: "groundHeat"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      text: root.viewModel.groundHeatText
      visible: text.length > 0
      wrapMode: Text.Wrap
    }

    Label {
      objectName: "operatorByteSummary"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      visible: root.viewModel.heavySeat || root.viewModel.commanderSeat
      text: "自定义下行 · " + root.viewModel.customByteSummary
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
      color: "#334155"
    }

    Label {
      objectName: "operatorPenaltyNotice"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      text: root.viewModel.operatorPenaltyNotice
      visible: text.length > 0
      wrapMode: Text.Wrap
      color: "#8B3B0F"
    }

    Loader {
      Layout.fillWidth: true
      Layout.preferredHeight: Math.min(root.availableWidth * 9 / 16, root.height * 0.52)
      active: root.simulationVideo !== null && root.viewModel.videoReception
      visible: active
      sourceComponent: SimulationVideoPreview {
        simulationVideo: root.simulationVideo
        sourceLabel: root.viewModel.commanderSeat ? "指挥席收到的图传 · 本机模拟录屏" : "本机模拟录屏"
      }
    }

    Label {
      objectName: "videoLogistics"
      Accessible.id: objectName
      Accessible.name: text
      text: root.viewModel.videoLogisticsText
      visible: root.simulationVideo !== null && text.length > 0
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      color: "#526078"
      wrapMode: Text.Wrap
    }

    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.viewModel.heavySeat && root.viewModel.draftContext.length > 0
      visible: active
      sourceComponent: HeavyResources { viewModel: root.viewModel }
    }

    Loader {
      id: sentryFees
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      visible: active
      active: root.viewModel.commanderSeat && root.viewModel.sentrySurcharge.length > 0
      sourceComponent: ColumnLayout {
        Label {
          objectName: "sentryStock"
          Accessible.id: objectName
          Accessible.name: text
          text: root.viewModel.sentryStockText
          Layout.fillWidth: true
          Layout.minimumWidth: 0
          wrapMode: Text.Wrap
        }
        RowLayout {
          Button {
            id: compare
            objectName: "sentryCompareButton"
            Accessible.id: objectName
            checkable: true
            text: checked ? "收起干预费用" : "核对干预费用"
          }
          ComboBox {
            id: command
            visible: compare.checked
            objectName: "sentryFeeCommand"
            Accessible.id: objectName
            Accessible.name: "待核对的哨兵操作"
            model: root.viewModel.sentryCommands
            textRole: "label"
            valueRole: "id"
            implicitContentWidthPolicy: ComboBox.WidestText
            Component.onCompleted: currentIndex = indexOfValue(7)
          }
        }
        Label {
          objectName: "sentrySurcharge"
          Accessible.id: objectName
          visible: compare.checked
          Layout.fillWidth: true
          Layout.minimumWidth: 0
          wrapMode: Text.Wrap
          text: root.viewModel.sentrySurcharge
        }
        Label {
          objectName: "sentryCostDetail"
          Accessible.id: objectName
          visible: compare.checked
          Layout.fillWidth: true
          Layout.minimumWidth: 0
          wrapMode: Text.Wrap
          color: "#526078"
          text: command.currentIndex < 0 ? ""
                : command.currentValue === 1 || command.currentValue === 3
                ? (root.viewModel.sentryAmmoTotals[command.currentValue] ?? "")
                : command.currentValue === 4
                ? root.viewModel.sentryHealTotal + " 实际方式和哨兵许可未知，不发送指令。"
                : (root.viewModel.sentryPostureChecks[command.currentValue] ?? "")
                + command.model[command.currentIndex].detail
                + " 实际方式未知，仅比较附加费，不发送指令。"
        }
        Connections {
          target: root.viewModel
          function onDraftContextChanged() {
            compare.checked = false
            command.currentIndex = command.indexOfValue(7)
          }
        }
      }
    }

    Loader {
      id: markEditor
      property bool editing: false
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      visible: active
      active: editing && root.viewModel.commanderSeat && root.viewModel.draftContext.length > 0
      sourceComponent: MapClickDraft { viewModel: root.viewModel }
      Connections {
        target: root.viewModel
        function onDraftContextChanged() { markEditor.editing = false }
      }
    }

    Frame {
      Layout.fillWidth: true
      visible: root.viewModel.personalConfigPath.length > 0
      padding: 12
      ColumnLayout {
        anchors.fill: parent
        RowLayout {
          Layout.fillWidth: true
          Label { text: "接收机器人" }
          ComboBox {
            id: receiverBox
            objectName: "receiverRobotBox"
            Accessible.name: "接收机器人"
            enabled: !root.viewModel.active
            model: root.viewModel.receiverChoices
            textRole: "label"
            valueRole: "id"
            implicitContentWidthPolicy: ComboBox.WidestTextWhenCompleted
            Component.onCompleted: currentIndex = indexOfValue(root.viewModel.configuredRobotId)
            Connections {
              target: root.viewModel
              function onIdentityChanged() {
                receiverBox.currentIndex = receiverBox.indexOfValue(root.viewModel.configuredRobotId)
              }
              function onStateChanged() {
                if (root.viewModel.active)
                  receiverBox.currentIndex = receiverBox.indexOfValue(root.viewModel.configuredRobotId)
              }
            }
          }
          Button {
            objectName: "saveReceiverButton"
            text: "保存步兵只读配置"
            enabled: !root.viewModel.active && receiverBox.currentIndex >= 0
            onClicked: root.viewModel.saveInfantryConfig(receiverBox.currentValue)
          }
        }
        Label {
          Layout.fillWidth: true
          text: (root.viewModel.active ? "停止数据源后可修改 · " : "个人配置 · ") + root.viewModel.personalConfigPath
          textFormat: Text.PlainText
          color: "#526078"
          wrapMode: Text.WrapAnywhere
        }
        Label {
          objectName: "configFeedbackLabel"
          Layout.fillWidth: true
          text: root.viewModel.configFeedback
          textFormat: Text.PlainText
          visible: text.length > 0
          wrapMode: Text.WrapAnywhere
        }
      }
    }

    Label {
      Layout.fillWidth: true
      objectName: "diagnosticLabel"
      Accessible.id: "diagnosticLabel"
      visible: root.viewModel.diagnosticText.length > 0
      text: root.viewModel.diagnosticText
      textFormat: Text.PlainText
      color: "#b42318"
      wrapMode: Text.WrapAnywhere
    }

    Label {
      objectName: "operatorEventHistory"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      visible: root.viewModel.operatorEventHistory.length > 0
      text: "本局比赛通知（最近 5 条，旧到新）\n" + root.viewModel.operatorEventHistory
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
      color: "#29486b"
    }

    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.viewModel.techCoreReading.freshness !== undefined
      visible: active
      sourceComponent: TechCorePanel { reading: root.viewModel.techCoreReading }
    }

    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.viewModel.runeReading.freshness !== undefined
      visible: active
      sourceComponent: RunePanel { reading: root.viewModel.runeReading }
    }

    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.viewModel.performanceReading.freshness !== undefined
      visible: active
      sourceComponent: PerformancePanel { reading: root.viewModel.performanceReading }
    }

    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.viewModel.sentryReading.freshness !== undefined
      visible: active
      sourceComponent: SentryPanel {
        reading: root.viewModel.sentryReading
        effectText: root.viewModel.sentryEffectText
      }
    }

    Label {
      objectName: "sentryPositionLabel"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      visible: text.length > 0
      text: root.viewModel.sentryPositionText
      textFormat: Text.PlainText
      color: "#31435f"
      wrapMode: Text.Wrap
    }

    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.viewModel.dartReading.freshness !== undefined
      visible: active
      sourceComponent: DartPanel { reading: root.viewModel.dartReading }
    }

    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.viewModel.commanderSeat && root.viewModel.draftContext.length > 0
      visible: active
      sourceComponent: DartCheck { viewModel: root.viewModel }
    }

    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.viewModel.sentryResultReading.freshness !== undefined
      visible: active
      sourceComponent: SentryResultPanel { reading: root.viewModel.sentryResultReading }
    }

    GridLayout {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      columns: root.availableWidth >= 900 ? 2 : 1
      columnSpacing: 16
      rowSpacing: 16

      InfoCard {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        heading: "当前机器人血量 · " + root.viewModel.dynamicStatusText
        value: root.viewModel.healthText
        valueObjectName: "healthValue"
        description: root.viewModel.dynamicSummary
        summaryObjectName: "dynamicSummary"
      }
      InfoCard {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        heading: "机器人身份与静态状态"
        value: root.viewModel.robotIdentityText
        valueObjectName: "identityValue"
        description: root.viewModel.staticSummary
        summaryObjectName: "staticSummary"
      }
      InfoCard {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        heading: "比赛状态"
        value: root.viewModel.gameText
        valueObjectName: "gameValue"
        description: root.viewModel.gameSummary
        summaryObjectName: "gameSummary"
      }
      InfoCard {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        heading: "己方当前经济"
        value: root.viewModel.economyText
        valueObjectName: "economyValue"
        description: root.viewModel.logisticsSummary
      }
    }

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 10
        Label {
          objectName: "moduleStatus"
          Accessible.id: "moduleStatus"
          text: "机器人模块 · " + root.viewModel.moduleStatusText
          font.bold: true
        }
        GridLayout {
          Layout.fillWidth: true
          columns: root.availableWidth >= 900 ? 2 : 1
          columnSpacing: 24
          rowSpacing: 10
          Repeater {
            model: root.viewModel.moduleRows
            delegate: Label {
              required property var modelData
              Layout.fillWidth: true
              Layout.preferredWidth: 1
              objectName: "module_" + modelData.field
              Accessible.id: objectName
              text: modelData.label + "：" + modelData.text
              textFormat: Text.PlainText
              wrapMode: Text.Wrap
              color: modelData.state === "online" || modelData.state === "permission_granted" ? "#067647"
                : (modelData.state === "offline" || modelData.state === "installation_invalid" ? "#b42318"
                  : (modelData.state === "stale" ? "#b45309" : "#526078"))
            }
          }
        }
        Label {
          objectName: "moduleSummary"
          Accessible.id: "moduleSummary"
          Layout.fillWidth: true
          text: root.viewModel.moduleSummary
          color: "#748096"
          wrapMode: Text.Wrap
        }
      }
    }

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 10
        Label {
          Layout.fillWidth: true
          objectName: "injuryStatus"
          Accessible.id: objectName
          text: "一次存活受伤统计 · " + root.viewModel.injuryStatusText
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "injurySummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.injurySummary
          wrapMode: Text.Wrap
        }
      }
    }

    Frame {
      objectName: "respawnPanel"
      Layout.fillWidth: true
      visible: !root.viewModel.preview && (root.viewModel.infantrySeat || root.viewModel.heavySeat)
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 10
        Label {
          Layout.fillWidth: true
          objectName: "respawnStatus"
          Accessible.id: objectName
          text: "复活状态 · " + root.viewModel.respawnStatusText
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "respawnSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.respawnSummary
          wrapMode: Text.Wrap
        }
        ProgressBar {
          Layout.fillWidth: true
          Accessible.name: "复活读条"
          visible: root.viewModel.respawnProgressRatio >= 0
          value: Math.min(1, Math.max(0, root.viewModel.respawnProgressRatio))
        }
        Label {
          Layout.fillWidth: true
          objectName: "respawnLife"
          Accessible.id: objectName
          text: root.viewModel.respawnLife
          wrapMode: Text.Wrap
        }
      }
    }

    Label {
      objectName: "baseDefenseCheck"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      text: root.viewModel.baseDefenseText
      visible: text.length > 0
      wrapMode: Text.Wrap
    }

    InfoCard {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      heading: "全局血量与剩余累计发弹量"
      description: root.viewModel.unitsSummary
      summaryObjectName: "unitsSummary"
    }

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview && root.viewModel.infantrySeat
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 10
        Label {
          Layout.fillWidth: true
          objectName: "mechanismStatus"
          Accessible.id: objectName
          text: "全局特殊机制 · " + root.viewModel.mechanismStatusText
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "mechanismSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.mechanismSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
      }
    }

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview && root.viewModel.infantrySeat
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 10
        Label {
          Layout.fillWidth: true
          objectName: "eliminationEventStatus"
          Accessible.id: objectName
          text: "最近一次比赛淘汰 · " + root.viewModel.eliminationEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "eliminationEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.eliminationEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "heavyBufferEventStatus"
          Accessible.id: objectName
          text: "最近一次进入强制退出缓冲期 · " + root.viewModel.heavyBufferEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "heavyBufferEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.heavyBufferEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "assemblyResultEventStatus"
          Accessible.id: objectName
          text: "最近一次装配结果 · " + root.viewModel.assemblyResultEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "assemblyResultEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.assemblyResultEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "moduleInstalledEventStatus"
          Accessible.id: objectName
          text: "最近一次重装安装 42 mm 模块 · " + root.viewModel.moduleInstalledEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "moduleInstalledEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.moduleInstalledEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "destroyedOutpostEventStatus"
          Accessible.id: objectName
          text: "最近一次前哨站被摧毁 · " + root.viewModel.destroyedOutpostEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "destroyedOutpostEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.destroyedOutpostEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "stoppedOutpostEventStatus"
          Accessible.id: objectName
          text: "最近一次对方前哨站停转 · " + root.viewModel.stoppedOutpostEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "stoppedOutpostEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.stoppedOutpostEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "baseArmorEventStatus"
          Accessible.id: objectName
          text: "最近一次对方基地护甲展开 · " + root.viewModel.baseArmorEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "baseArmorEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.baseArmorEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          text: "本局比赛通知（最近 5 条，旧到新）"
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "eventHistorySummary"
          Accessible.id: objectName
          text: root.viewModel.eventHistorySummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "outpostEventStatus"
          Accessible.id: objectName
          text: "最近一次前哨阵地控制变化 · " + root.viewModel.outpostEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "outpostEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.outpostEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "baseEventStatus"
          Accessible.id: objectName
          text: "最近一次基地阵地控制变化 · " + root.viewModel.baseEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "baseEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.baseEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "runeEventStatus"
          Accessible.id: objectName
          text: "最近一次能量机关激活 · " + root.viewModel.runeEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "runeEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.runeEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "runeResultEventStatus"
          Accessible.id: objectName
          text: "最近一次大能量机关成功激活结果 · " + root.viewModel.runeResultEventStatus
          font.bold: true
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          objectName: "runeResultEventSummary"
          Accessible.id: objectName
          visible: text.length > 0
          text: root.viewModel.runeResultEventSummary
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
        }
      }
    }

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 10
        Label { text: "逐消息接收状态"; font.bold: true }
        Repeater {
          id: topicList
          // Keep delegates for a stable topic count. Receipt times belong to diagnostics.
          readonly property var rows: root.viewModel.visibleTopicRows
          model: rows.length
          delegate: RowLayout {
            required property int index
            readonly property var modelData: topicList.rows[index] ?? ({topic: "", state: ""})
            Layout.fillWidth: true
            Label {
              Layout.fillWidth: true
              text: modelData.topic
              wrapMode: Text.WrapAnywhere
              color: "#526078"
            }
            Label {
              objectName: modelData.topic + "Status"
              text: modelData.state
              color: modelData.stale ? "#b45309" : (modelData.received ? "#067647" : "#748096")
            }
          }
        }
        Label {
          Layout.fillWidth: true
          visible: root.viewModel.infantrySeat
          text: "图传 UDP 收包计数可在“运行信息”查看。"
          color: "#748096"
          wrapMode: Text.Wrap
        }
      }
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
