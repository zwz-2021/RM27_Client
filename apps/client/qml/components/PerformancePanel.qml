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

    ReadingHeader {
      Layout.columnSpan: grid.columns === 3 ? 1 : grid.columns
      Layout.preferredWidth: 158
      title: "性能选择同步"
      statusKey: "performanceFreshness"
      freshness: root.reading.freshness ?? ""
      attention: root.reading.stale === true
      sideBySide: grid.columns !== 3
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
