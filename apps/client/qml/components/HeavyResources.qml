import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

GridLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property bool ready: viewModel.heavySeat && viewModel.draftContext.length > 0
                                && viewModel.sessionReading.identityReady === true
  readonly property var commands: ready ? viewModel.commandStates : ({})
  Layout.fillWidth: true
  columns: width >= 830 ? 2 : 1
  uniformCellWidths: true
  columnSpacing: 14
  rowSpacing: 14

  TaskText {
    Layout.columnSpan: root.columns
    visible: !root.ready
    text: "等待重装身份和当前局次确认。"
    color: Theme.amber
  }

  ColumnLayout {
    Layout.alignment: Qt.AlignTop
    Layout.fillWidth: true
    Layout.preferredWidth: 1
    visible: root.ready
    spacing: 14
    ReadingGroup {
      heading: "重装资源"
      summary: "当前金币　" + root.viewModel.heavyBalance
      TaskText {
        objectName: "heavyPosition"
        text: root.viewModel.heavyPositionText
      }
      Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
      TaskText {
        objectName: "heavyLauncherCondition"
        text: root.viewModel.launcherCondition
      }
    }
    ReadingGroup {
      heading: "本机增益"
      summary: "B　补给"
      summaryColor: Theme.muted
      TaskText {
        text: root.viewModel.exchangeBuffText
      }
      Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
      TaskText {
        objectName: "heavyBuffs"
        text: root.viewModel.heavyBuffText || "暂无其他增益上报"
        color: root.viewModel.heavyBuffText ? Theme.white : Theme.muted
      }
    }
  }

  ReadingGroup {
    visible: root.ready
    heading: "复活核对"
    summary: root.viewModel.respawnLife
    summaryColor: root.viewModel.staticReading.reportsDeath ? Theme.amber : Theme.aqua
    TaskValue {
      objectName: "heavyFreeRespawn"
      caption: "免费复活"
      value: root.viewModel.freeRespawnText
    }
    TaskValue {
      objectName: "heavyPaidRespawn"
      caption: "付费复活"
      value: root.viewModel.paidRespawnText
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
    CommandReceipt { command: root.commands.confirmRespawn; actionText: "免费复活" }
    CommandReceipt { command: root.commands.immediateRespawn; actionText: "立即复活" }
    TaskText {
      visible: !root.commands.confirmRespawn?.requestId && !root.commands.immediateRespawn?.requestId
      text: "本机暂无复活请求"
      color: Theme.muted
    }
    TaskText {
      text: "返回图传后按 B 查看补给和回执。战亡待复活时按 R 核对资格，复活以实收存活状态为准。"
      color: Theme.muted
      font.pixelSize: 14
    }
  }
}
