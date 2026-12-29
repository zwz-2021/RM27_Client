import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  Layout.fillWidth: true
  spacing: 12

  // 赛况、经济、全局数组按各自报文更新。沿用展示层的己敌解释和完整的 64 位金币文字。
  GridLayout {
    Layout.fillWidth: true
    columns: root.width >= 900 ? 2 : 1
    uniformCellWidths: true
    columnSpacing: 18
    rowSpacing: 12
    ReadingGroup {
      heading: "比赛状态"
      summaryId: "gameValue"
      summary: root.viewModel.gameText
      TaskText {
        objectName: "gameSummary"
        text: root.viewModel.gameSummary
        lineHeight: 1.3
      }
    }
    ReadingGroup {
      heading: "己方当前金币"
      summaryId: "economyValue"
      summary: root.viewModel.economyText
      TaskText {
        objectName: "logisticsSummary"
        text: root.viewModel.logisticsSummary
        lineHeight: 1.3
      }
    }
  }

  ReadingGroup {
    heading: "全局单位与累计数据"
    summary: root.viewModel.unitsReading.available ? (root.viewModel.unitsReading.alliedBlue ? "己方 · 蓝" : "己方 · 红") : ""
    summaryColor: root.viewModel.unitsReading.alliedBlue ? Theme.blue : Theme.red
    TaskText {
      objectName: "unitsSummary"
      text: root.viewModel.unitsSummary
      lineHeight: 1.28
    }
    TaskText {
      objectName: "baseDefenseCheck"
      visible: !!text
      text: root.viewModel.baseDefenseText
      color: Theme.muted
    }
  }
  TaskText {
    text: "— 表示报文未提供该值。前哨的 R 和 B 固定代表红方、蓝方。"
    font.pixelSize: 14
    color: Theme.muted
  }
}
