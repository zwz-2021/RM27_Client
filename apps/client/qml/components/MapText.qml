import QtQuick
import "Theme.js" as Theme

Text {
  color: Theme.white
  font.family: Theme.bodyFont
  font.pixelSize: 15
  textFormat: Text.PlainText
  wrapMode: Text.Wrap
  Accessible.id: objectName
  Accessible.name: text
}
