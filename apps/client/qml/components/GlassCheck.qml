import QtQuick
import QtQuick.Controls
import "Theme.js" as Theme

CheckBox {
  id: root
  Accessible.id: objectName
  Accessible.name: text
  implicitHeight: Math.max(36, implicitContentHeight + 8)
  padding: 2
  spacing: 9
  hoverEnabled: true
  indicator: Rectangle {
    x: 2
    anchors.verticalCenter: parent.verticalCenter
    width: 19
    height: 19
    radius: 2
    color: root.checked ? "#443ca3a6" : "#64070d10"
    border.width: root.visualFocus ? 2 : 1
    border.color: root.visualFocus ? "white" : root.checked || root.hovered ? Theme.aqua : "#849497"
    Rectangle {
      anchors.centerIn: parent
      visible: root.checked
      width: 11
      height: 6
      rotation: -45
      color: "transparent"
      Rectangle { width: 2; height: parent.height; color: Theme.aqua }
      Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2; color: Theme.aqua }
    }
  }
  contentItem: Text {
    text: root.text
    textFormat: Text.PlainText
    font.family: Theme.bodyFont
    font.pixelSize: 15
    color: !root.enabled ? Theme.muted : root.checked ? Theme.aqua : Theme.white
    leftPadding: root.indicator.width + root.spacing
    wrapMode: Text.Wrap
    verticalAlignment: Text.AlignVCenter
  }
}
