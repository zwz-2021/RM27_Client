import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

Text {
  Layout.fillWidth: true
  Layout.minimumWidth: 0
  Accessible.id: objectName
  Accessible.name: text
  textFormat: Text.PlainText
  font.family: Theme.bodyFont
  font.pixelSize: 15
  wrapMode: Text.Wrap
  color: Theme.white
}
