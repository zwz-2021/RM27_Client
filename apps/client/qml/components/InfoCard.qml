import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  required property string heading
  property string value: ""
  property string description: ""
  property string valueObjectName: ""
  property alias descriptionObjectName: summaryLabel.objectName
  property alias summaryObjectName: summaryLabel.objectName
  padding: 20

  background: Rectangle {
    color: "#ffffff"
    radius: 8
    border.color: "#dde3ec"
  }

  component CardLabel: Label {
    Layout.fillWidth: true
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
  }

  ColumnLayout {
    anchors.fill: parent
    spacing: 12
    CardLabel {
      text: root.heading
      color: "#526078"
      font.pixelSize: 14
      wrapMode: Text.WrapAnywhere
    }
    CardLabel {
      objectName: root.valueObjectName
      Accessible.id: objectName
      visible: root.value.length > 0
      text: root.value
      color: "#17243b"
      font.pixelSize: 24
      font.bold: true
    }
    CardLabel {
      id: summaryLabel
      Accessible.id: objectName
      Accessible.name: text
      text: root.description
      color: "#526078"
    }
  }
}
