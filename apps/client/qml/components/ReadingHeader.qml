import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

GridLayout {
  id: root
  required property string title
  required property string statusKey
  required property string freshness
  required property bool attention
  property bool sideBySide: false
  property bool wrapTitle: false

  Layout.fillWidth: true
  columns: sideBySide ? 2 : 1
  columnSpacing: 12
  rowSpacing: 4

  Label {
    Layout.fillWidth: root.wrapTitle
    text: root.title
    color: "#17243b"
    font.pixelSize: 17
    font.bold: true
    wrapMode: root.wrapTitle ? Text.Wrap : Text.NoWrap
  }
  Label {
    objectName: root.statusKey
    Accessible.id: objectName
    text: root.freshness
    color: root.attention ? "#9a4a07" : "#526078"
    font.pixelSize: 14
  }
}
