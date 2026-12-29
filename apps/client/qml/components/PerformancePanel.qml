import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

ReadingGroup {
  id: root
  required property var reading
  required property var robot
  objectName: "performancePanel"
  heading: "官方性能同步"
  summaryId: "performanceFreshness"
  summary: reading.freshness ?? "等待本机身份"
  summaryColor: reading.stale ? Theme.amber : Theme.aqua

  TaskValue {
    objectName: "performanceChassis"
    caption: "底盘性能"
    value: root.reading.chassis ?? "—"
  }
  TaskValue {
    objectName: "performanceShooter"
    caption: "发射机构性能"
    value: root.reading.shooter ?? "—"
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  TaskText {
    text: "本机静态上限"
    font.bold: true
  }
  SampleValue { caption: "血量上限"; reading: root.robot.maxHealth; unit: " 点" }
  SampleValue { caption: "热量上限"; reading: root.robot.maxHeat }
  SampleValue { caption: "每秒冷却"; reading: root.robot.cooldownText }
  TaskText {
    text: "请在官方端选择性能。上限来自静态状态，不能用来推断已选性能。"
    color: Theme.muted
    font.pixelSize: 14
  }
}
