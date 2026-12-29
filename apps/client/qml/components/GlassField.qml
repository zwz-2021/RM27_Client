import QtQuick
import QtQuick.Controls
import "Theme.js" as Theme

TextField {
  id: root
  property bool invalid: false
  Accessible.id: objectName
  implicitHeight: 40
  leftPadding: 10
  rightPadding: 10
  font.family: Theme.bodyFont
  font.pixelSize: 16
  color: enabled ? Theme.white : Theme.muted
  placeholderTextColor: "#98aaaf"
  selectedTextColor: "#06191b"
  selectionColor: Theme.aqua
  selectByMouse: true
  background: Rectangle {
    radius: 2
    color: root.activeFocus ? "#102326" : "#85070e11"
    border.color: root.invalid ? Theme.amber : root.activeFocus ? Theme.aqua : "#586367"
    border.width: root.activeFocus ? 2 : 1
  }
}
