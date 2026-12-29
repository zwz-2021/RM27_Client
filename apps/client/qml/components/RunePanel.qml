import QtQuick
import "Theme.js" as Theme

ReadingGroup {
  id: root
  required property var reading
  objectName: "runePanel"
  heading: "本方能量机关"
  summaryId: "runeFreshness"
  summary: reading.freshness ?? "等待本机身份"
  summaryColor: reading.stale ? Theme.amber : Theme.aqua

  TaskValue {
    objectName: "runeStatus"
    caption: "机关状态"
    value: root.reading.status ?? "—"
  }
  TaskValue {
    objectName: "runeArms"
    caption: "已激活灯臂"
    value: root.reading.arms ?? "—"
    ink: root.reading.invalidArms ? Theme.amber : Theme.white
  }
  TaskValue {
    objectName: "runeAverage"
    caption: "平均环数"
    value: root.reading.average ?? "—"
    ink: root.reading.validScore ? Theme.aqua : Theme.muted
  }
  TaskText {
    text: "请在官方端激活机关。仅在大机关激活过程中标亮有效成绩。"
    color: Theme.muted
    font.pixelSize: 14
  }
}
