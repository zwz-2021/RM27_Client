import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

RowLayout {
  id: root
  required property string caption
  required property string value
  property color ink: Theme.white
  Layout.fillWidth: true
  spacing: 8

  TaskText {
    Layout.fillWidth: false
    Layout.alignment: Qt.AlignTop
    text: root.caption
    color: Theme.muted
    font.pixelSize: 14
  }
  TaskText {
    objectName: root.objectName ? root.objectName + "Value" : ""
    text: root.value || "未提供"
    color: root.ink
    horizontalAlignment: Text.AlignRight
    font.bold: true
  }
}
