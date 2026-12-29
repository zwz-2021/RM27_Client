import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

// 准备阶段也可对照两种方式。这里只读报价，不选择方式或生成干预草稿。
ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  signal back()
  spacing: 10

  RowLayout {
    Layout.fillWidth: true
    TaskText { text: "费用对照"; font.bold: true; color: Theme.aqua }
    GlassButton {
      objectName: "backFromSentryFees"
      text: "返回干预"
      onClicked: root.back()
    }
  }
  TaskText {
    objectName: "sentrySurcharge"
    text: root.viewModel.sentrySurcharge || "等待本局金币与控制方式。"
  }
  Repeater {
    model: root.viewModel.sentryCommands.filter(entry => entry.minimumRounds !== undefined
                                                  || entry.id === ClientViewModel.SentryRemoteHeal)
    delegate: ColumnLayout {
      id: item
      required property var modelData
      Layout.fillWidth: true
      spacing: 5
      Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
      TaskText { text: item.modelData.name; font.bold: true }
      TaskText {
        text: item.modelData.id === ClientViewModel.SentryRemoteHeal
              ? root.viewModel.sentryHealTotal || "等待比赛剩余时间。"
              : root.viewModel.sentryAmmoTotals[item.modelData.id] || "暂无估价。"
        font.pixelSize: 14
        color: Theme.muted
      }
    }
  }
  TaskText {
    text: "付费复活另核原价。切换姿态只计干预附加费。"
    font.pixelSize: 14
    color: Theme.muted
  }
}
