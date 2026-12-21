import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  objectName: "performancePanel"
  required property var reading
  padding: 16

  background: Rectangle {
    color: "#ffffff"
    radius: 8
    border.color: "#dde3ec"
  }

  GridLayout {
    id: grid
    anchors.fill: parent
    columns: root.availableWidth >= 620 ? 3 : root.availableWidth >= 400 ? 2 : 1
    columnSpacing: 16
    rowSpacing: 12

    GridLayout {
      Layout.columnSpan: grid.columns === 3 ? 1 : grid.columns
      Layout.fillWidth: true
      Layout.preferredWidth: 158
      columns: grid.columns === 3 ? 1 : 2
      columnSpacing: 12
      rowSpacing: 4

      Label {
        text: "性能选择同步"
        color: "#17243b"
        font.pixelSize: 17
        font.bold: true
      }
      Label {
        objectName: "performanceFreshness"
        Accessible.id: objectName
        text: root.reading.freshness ?? ""
        color: root.reading.stale ? "#9a4a07" : "#526078"
        font.pixelSize: 14
      }
    }

    ReadingValue {
      Layout.preferredWidth: 215
      caption: "底盘性能"
      key: "performanceChassis"
      value: root.reading.chassis ?? ""
    }
    ReadingValue {
      Layout.preferredWidth: 215
      caption: "发射性能"
      key: "performanceShooter"
      value: root.reading.shooter ?? ""
    }
  }
}
