import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
  id: entry
  required property var modelData
  required property bool compact
  readonly property string prefix: "buff_" + modelData.key + "_"
  Layout.fillWidth: true
  spacing: 10

  component Cell: Label {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Accessible.id: objectName
    textFormat: Text.PlainText
    font.pixelSize: 14
    wrapMode: Text.Wrap
    color: "#526078"
  }

  Rectangle {
    Layout.fillWidth: true
    implicitHeight: 1
    color: "#e4e9f1"
  }
  GridLayout {
    Layout.fillWidth: true
    // 窄屏把实收秒数和估算另放一行，首行保留类型、数值与同步状态。
    columns: entry.compact ? 3 : 5
    columnSpacing: 12
    rowSpacing: 5

    Cell {
      Layout.row: 0
      Layout.column: 0
      Layout.preferredWidth: 165
      objectName: entry.prefix + "label"
      text: entry.modelData.label
      color: "#17243b"
      font.weight: Font.DemiBold
    }
    Cell {
      Layout.row: 0
      Layout.column: 1
      Layout.preferredWidth: 132
      objectName: entry.prefix + "level"
      text: entry.modelData.level
      color: "#17243b"
      font.pixelSize: 16
      font.bold: true
    }
    Cell {
      Layout.row: entry.compact ? 1 : 0
      Layout.column: entry.compact ? 0 : 2
      Layout.columnSpan: entry.compact ? 2 : 1
      Layout.preferredWidth: 330
      objectName: entry.prefix + "report"
      text: entry.modelData.report
    }
    Cell {
      Layout.row: entry.compact ? 1 : 0
      Layout.column: entry.compact ? 2 : 3
      Layout.preferredWidth: 175
      objectName: entry.prefix + "estimate"
      text: entry.modelData.estimate
      horizontalAlignment: entry.compact ? Text.AlignRight : Text.AlignLeft
    }
    Cell {
      Layout.row: 0
      Layout.column: entry.compact ? 2 : 4
      Layout.preferredWidth: 72
      objectName: entry.prefix + "status"
      text: entry.modelData.status
      horizontalAlignment: Text.AlignRight
      color: entry.modelData.stale ? "#a44607" : "#1855a5"
      font.weight: Font.DemiBold
    }
  }
}
