import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

GridLayout {
  id: root
  required property ClientViewModel viewModel

  columns: width >= 900 ? 2 : 1
  columnSpacing: 16
  rowSpacing: 16

  component ReadingCard: InfoCard {
    Layout.fillWidth: true
    Layout.preferredWidth: 1
  }

  ReadingCard {
    heading: "当前机器人血量 · " + root.viewModel.dynamicStatusText
    value: root.viewModel.healthText
    valueObjectName: "healthValue"
    description: root.viewModel.dynamicSummary
    descriptionObjectName: "dynamicSummary"
  }
  ReadingCard {
    heading: "机器人身份与静态状态"
    value: root.viewModel.robotIdentityText
    valueObjectName: "identityValue"
    description: root.viewModel.staticSummary
    descriptionObjectName: "staticSummary"
  }
  ReadingCard {
    heading: "比赛状态"
    value: root.viewModel.gameText
    valueObjectName: "gameValue"
    description: root.viewModel.gameSummary
    descriptionObjectName: "gameSummary"
  }
  ReadingCard {
    heading: "己方当前经济"
    value: root.viewModel.economyText
    valueObjectName: "economyValue"
    description: root.viewModel.logisticsSummary
    descriptionObjectName: "logisticsSummary"
  }
}
