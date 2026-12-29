import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

ColumnLayout {
  id: root
  objectName: "dartPanel"
  required property var reading
  property bool showOpportunities: true
  spacing: 6

  TaskValue {
    objectName: "dartGate"
    caption: "闸门状态"
    value: root.reading.gate ?? "等待同步"
    ink: root.reading.gateCode === undefined ? Theme.amber : Theme.white
  }
  TaskValue {
    objectName: "dartTarget"
    caption: "实收目标"
    value: root.reading.target ?? "等待同步"
    ink: root.reading.targetId === undefined ? Theme.amber : Theme.white
  }
  TaskText {
    objectName: "dartFreshness"
    visible: root.reading.gateCode === undefined || root.reading.targetId === undefined
    text: root.reading.freshness || "等待本局飞镖状态"
    color: root.reading.attention ? Theme.amber : Theme.muted
    font.pixelSize: 14
  }
  // 时钟只能给出累计产生的次数，不能从本机提交或最近门态扣算剩余。
  TaskValue {
    objectName: "dartGenerated"
    visible: root.showOpportunities
    caption: "开闸机会"
    value: root.reading.generated ?? "累计产生未知"
  }
  TaskValue {
    objectName: "dartRemaining"
    visible: root.showOpportunities
    caption: "实际剩余机会"
    value: "待核实"
    ink: Theme.amber
  }
}
