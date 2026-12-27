import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
  id: root
  required property string caption
  required property string key
  required property string value
  property color ink: "#17243b"
  Layout.fillWidth: true
  Layout.minimumWidth: 0
  spacing: 4

  Label {
    Layout.fillWidth: true
    text: root.caption
    color: "#526078"
    font.pixelSize: 14
    wrapMode: Text.Wrap
  }
  Label {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    objectName: root.key
    Accessible.id: objectName
    text: root.value
    textFormat: Text.PlainText
    color: root.ink
    font.pixelSize: 17
    font.bold: true
    wrapMode: Text.Wrap
  }
}
