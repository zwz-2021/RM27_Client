import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  objectName: "sentryPanel"
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.sentryReading
  signal back()
  spacing: 8

  TaskValue {
    caption: "哨兵姿态"
    objectName: "sentryFreshness"
    value: root.reading.freshness || "等待同步"
    ink: root.reading.attention ? Theme.amber : Theme.aqua
  }
  TaskText {
    objectName: "sentryPositionLabel"
    text: root.viewModel.sentryPositionText
    color: Theme.muted
    font.pixelSize: 14
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  TaskValue { objectName: "sentryPosture"; caption: "当前姿态"; value: root.reading.posture ?? "—" }
  RowLayout {
    Layout.fillWidth: true
    spacing: 18
    TaskValue { objectName: "sentryPowered"; caption: "强化"; value: root.reading.powered ?? "—" }
    TaskValue { objectName: "sentryWeakened"; caption: "弱化"; value: root.reading.weakened ?? "—" }
  }
  TaskText {
    objectName: "sentryEffect"
    text: root.viewModel.sentryEffectText
    visible: !!text
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  TaskValue {
    objectName: "sentrySelectionWindow"
    caption: "方式选择"
    value: root.reading.selectionWindow ?? "时段未知"
  }
  TaskText {
    objectName: "sentryPostureLimits"
    visible: root.reading.weakenedAfterSeconds !== undefined
    text: "同一姿态累计超过 " + root.reading.weakenedAfterSeconds + " 秒后弱化。各姿态强化累计上限 "
          + root.reading.poweredLimitSeconds + " 秒，切换冷却 " + root.reading.cooldownSeconds + " 秒。"
    font.pixelSize: 14
    color: Theme.muted
  }
  TaskText {
    text: "同步未提供累计时长和上次切换时间，剩余时间待现场核对。"
    color: Theme.amber
    font.pixelSize: 14
  }
  GlassButton {
    objectName: "backFromPosture"
    Layout.fillWidth: true
    text: "返回哨兵"
    onClicked: root.back()
  }
}
