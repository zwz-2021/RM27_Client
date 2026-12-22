import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  objectName: "dartPanel"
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
    columns: root.availableWidth >= 800 ? 4 : root.availableWidth >= 520 ? 3
             : root.availableWidth >= 360 ? 2 : 1
    columnSpacing: 16
    rowSpacing: 12

    GridLayout {
      Layout.columnSpan: grid.columns >= 3 ? 1 : grid.columns
      Layout.preferredWidth: 120
      Layout.fillWidth: true
      columns: grid.columns >= 3 ? 1 : 2
      columnSpacing: 12
      rowSpacing: 4

      Label {
        text: "飞镖状态"
        color: "#17243b"
        font.pixelSize: 17
        font.bold: true
      }
      Label {
        objectName: "dartFreshness"
        Accessible.id: objectName
        text: root.reading.freshness ?? ""
        color: root.reading.attention ? "#9a4a07" : "#526078"
        font.pixelSize: 14
      }
    }

    ReadingValue {
      Layout.preferredWidth: 196
      caption: "当前目标"
      key: "dartTarget"
      value: root.reading.target ?? ""
    }
    ReadingValue {
      Layout.preferredWidth: 196
      caption: "闸门状态"
      key: "dartGate"
      value: root.reading.gate ?? ""
    }

    GridLayout {
      Layout.columnSpan: grid.columns === 4 ? 1 : grid.columns
      Layout.preferredWidth: 236
      Layout.fillWidth: true
      columns: grid.columns === 4 ? 2 : root.availableWidth >= 304 ? 3 : 1
      columnSpacing: 12
      rowSpacing: 4

      Label {
        Layout.columnSpan: grid.columns === 4 ? 2 : 1
        text: "开闸机会"
        color: "#526078"
        font.pixelSize: 14
      }
      Label {
        objectName: "dartGenerated"
        Accessible.id: objectName
        text: root.reading.generated ?? ""
        color: "#17243b"
        font.pixelSize: 17
        font.bold: true
      }
      Label {
        Layout.fillWidth: true
        objectName: "dartRemaining"
        Accessible.id: objectName
        text: "实际剩余未知"
        color: "#526078"
        font.pixelSize: 14
      }
    }
  }
}
