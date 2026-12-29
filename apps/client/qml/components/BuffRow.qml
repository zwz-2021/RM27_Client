import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

ColumnLayout {
  id: entry
  required property var modelData
  required property bool compact
  readonly property string prefix: "buff_" + modelData.key + "_"
  readonly property bool stale: modelData.stale
  readonly property bool spent: modelData.estimatedSeconds === 0
  Layout.fillWidth: true
  spacing: 9

  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  GridLayout {
    Layout.fillWidth: true
    columns: entry.compact ? 3 : 5
    columnSpacing: 12
    rowSpacing: 5

    TaskText {
      Layout.row: 0
      Layout.column: 0
      Layout.preferredWidth: 162
      objectName: entry.prefix + "label"
      text: entry.modelData.label
      color: entry.stale ? Theme.muted : Theme.white
      font.bold: true
    }
    TaskText {
      Layout.row: 0
      Layout.column: 1
      Layout.preferredWidth: 120
      objectName: entry.prefix + "level"
      text: entry.modelData.level
      color: entry.stale ? Theme.muted : entry.modelData.levelValue < 0 ? Theme.amber : Theme.white
      font.pixelSize: 17
      font.bold: true
    }
    TaskText {
      Layout.row: entry.compact ? 1 : 0
      Layout.column: entry.compact ? 0 : 2
      Layout.columnSpan: entry.compact ? 2 : 1
      Layout.preferredWidth: 320
      objectName: entry.prefix + "report"
      text: entry.modelData.report
      color: Theme.muted
      font.pixelSize: 14
    }
    TaskText {
      Layout.row: entry.compact ? 1 : 0
      Layout.column: entry.compact ? 2 : 3
      Layout.preferredWidth: 144
      objectName: entry.prefix + "estimate"
      // 超时仍可核对原报文，不再给出看起来还有效的倒数。
      text: entry.stale ? "仅供回看" : entry.modelData.estimate
      color: entry.stale ? Theme.muted : entry.spent ? Theme.amber : Theme.white
      horizontalAlignment: entry.compact ? Text.AlignRight : Text.AlignLeft
    }
    TaskText {
      Layout.row: 0
      Layout.column: entry.compact ? 2 : 4
      Layout.preferredWidth: 90
      objectName: entry.prefix + "status"
      text: entry.modelData.status
      horizontalAlignment: Text.AlignRight
      color: entry.stale ? Theme.amber : Theme.aqua
      font.bold: true
    }
  }
}
