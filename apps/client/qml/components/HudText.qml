import QtQuick
import "Theme.js" as Theme

// 比赛数字随底板分配宽度，缺值由调用方标注。边缘阴影保证亮画面也可读。
Text {
  property bool numeric: true
  Accessible.id: objectName
  Accessible.name: text
  textFormat: Text.PlainText
  color: Theme.white
  font.family: numeric ? Theme.numberFont : Theme.bodyFont
  font.pixelSize: numeric ? 17 : 14
  font.bold: true
  fontSizeMode: Text.HorizontalFit
  minimumPixelSize: 11
  style: Text.Outline
  styleColor: "#9a000000"
  horizontalAlignment: Text.AlignHCenter
  verticalAlignment: Text.AlignVCenter
}
