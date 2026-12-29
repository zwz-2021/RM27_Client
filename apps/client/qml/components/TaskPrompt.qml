import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Theme.js" as Theme

Button {
  id: root
  required property string lead
  required property string keyHint
  property color accent: "#aaf5ff"
  Accessible.id: objectName
  Accessible.name: lead + " · " + keyHint + " · " + text
  hoverEnabled: true
  implicitHeight: 42
  leftPadding: 16
  rightPadding: 16
  topPadding: 7
  bottomPadding: 7
  contentItem: RowLayout {
    spacing: 12
    TaskText { text: root.lead; font.pixelSize: 14; color: "#d2eeee"; font.bold: true }
    Rectangle {
      Layout.preferredWidth: 25
      Layout.preferredHeight: 26
      radius: 2
      color: "#a31a2830"
      border.color: root.accent
      HudText { anchors.centerIn: parent; text: root.keyHint; color: root.accent; font.pixelSize: 16 }
    }
    TaskText { text: root.text; font.pixelSize: 16; font.bold: true }
  }
  background: Rectangle {
    color: root.down ? "#de244b55" : root.hovered ? "#de173842" : "#cb0d171f"
    border.color: root.visualFocus || root.hovered ? root.accent : "#77c0faff"
    border.width: root.visualFocus ? 2 : 1
    Rectangle { width: 3; height: parent.height; color: root.accent }
  }
}
