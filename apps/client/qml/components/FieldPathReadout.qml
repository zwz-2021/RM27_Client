import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

ReadingGroup {
  id: root
  required property var reading
  required property FieldRoute routeLayer
  readonly property bool warning: reading.state === "无法落图"
  heading: "最近路径"
  summaryId: "fieldPathStatus"
  summary: reading.state ?? ""
  summaryColor: warning ? Theme.amber : routeLayer.visible ? Theme.aqua : Theme.muted

  GridLayout {
    Layout.fillWidth: true
    columns: 2
    uniformCellWidths: true
    columnSpacing: 8
    FieldValue { objectName: "fieldPathSender"; caption: "发送者"; reading: root.reading.sender ?? ""; unit: "" }
    FieldValue { objectName: "fieldPathIntention"; caption: "意图"; reading: root.reading.intention ?? ""; unit: "" }
    FieldValue { objectName: "fieldPathX"; caption: "起点 X"; reading: root.reading.x ?? "" }
    FieldValue { objectName: "fieldPathY"; caption: "起点 Y"; reading: root.reading.y ?? "" }
  }
  TaskText {
    objectName: "fieldPathDetail"
    visible: !!text
    text: root.reading.detail ?? ""
    font.pixelSize: 14
    color: root.warning ? Theme.amber : Theme.muted
  }
}
