import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
  id: root
  required property string key
  required property string heading
  required property string status
  required property string summary

  Layout.fillWidth: true
  spacing: 10

  Label {
    Layout.fillWidth: true
    objectName: root.key + "Status"
    Accessible.id: objectName
    text: root.heading + " · " + root.status
    font.bold: true
    wrapMode: Text.Wrap
  }
  Label {
    Layout.fillWidth: true
    objectName: root.key + "Summary"
    Accessible.id: objectName
    visible: text.length > 0
    text: root.summary
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
  }
}
