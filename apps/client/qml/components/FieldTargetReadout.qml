import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

ReadingGroup {
  id: root
  required property var reading
  required property FieldMarkers markerLayer
  heading: "实收标记"
  summaryId: "fieldMapClickStatus"
  summary: reading.state ?? ""
  summaryColor: markerLayer.targetVisible ? Theme.amber : Theme.muted

  component MarkerLine: TaskText {
    property bool warning: false
    visible: !!text
    color: warning ? Theme.amber : Theme.white
    font.pixelSize: 14
  }
  RowLayout {
    Layout.fillWidth: true
    visible: !!root.reading.scope
    MarkerLine { objectName: "fieldMapClickScope"; text: root.reading.scope ?? "" }
    MarkerLine { objectName: "fieldMapClickKind"; text: root.reading.kind ?? "" }
  }
  MarkerLine {
    objectName: "fieldMapClickIcon"
    text: root.reading.icon ?? ""
    warning: !!root.reading.badIcon
  }
  MarkerLine {
    objectName: "fieldMapClickRecipients"
    text: root.reading.recipients ?? ""
    warning: !!root.reading.badPadding
  }
  MarkerLine {
    objectName: "fieldMapClickTarget"
    text: root.reading.target ?? ""
    warning: !!root.reading.badPoint
  }
}
