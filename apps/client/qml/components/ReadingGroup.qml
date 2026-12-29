import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Theme.js" as Theme

Frame {
  id: root
  required property string heading
  property string summary: ""
  property color summaryColor: Theme.aqua
  property alias summaryId: primary.objectName
  default property alias entries: fields.data
  Layout.fillWidth: true
  Layout.preferredWidth: 1
  Layout.minimumWidth: 0
  Layout.alignment: Qt.AlignTop
  padding: 15
  background: Rectangle {
    color: "#2404080b"
    border.color: Theme.rule
    radius: 2
  }
  contentItem: ColumnLayout {
    id: fields
    spacing: 8
    RowLayout {
      Layout.fillWidth: true
      spacing: 12
      TaskText {
        Layout.fillWidth: false
        text: root.heading
        font.pixelSize: 17
        font.bold: true
      }
      TaskText {
        id: primary
        text: root.summary
        horizontalAlignment: Text.AlignRight
        font.pixelSize: 17
        font.bold: true
        color: root.summaryColor
      }
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  }
}
