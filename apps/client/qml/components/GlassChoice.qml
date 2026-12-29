import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Theme.js" as Theme

// 未选择时保留 -1。只有操作手选择后，表单才将索引映射到协议值。
ComboBox {
  id: root
  property string prompt: "未选"
  Accessible.id: objectName
  Layout.fillWidth: true
  Layout.minimumWidth: 0
  implicitHeight: 40
  currentIndex: -1
  displayText: currentIndex < 0 ? prompt : currentText
  hoverEnabled: true
  wheelEnabled: false
  font.family: Theme.bodyFont
  font.pixelSize: 15
  palette.window: "#182326"
  palette.base: "#162125"
  palette.button: "#182326"
  palette.text: Theme.white
  palette.buttonText: Theme.white
  palette.highlight: "#17515b"
  palette.highlightedText: Theme.white
  contentItem: Text {
    text: root.displayText
    font: root.font
    color: root.enabled && root.currentIndex >= 0 ? Theme.white : Theme.muted
    elide: Text.ElideRight
    leftPadding: 5
    verticalAlignment: Text.AlignVCenter
  }
  indicator: Text {
    x: root.width - width - 9
    anchors.verticalCenter: parent.verticalCenter
    text: "▾"
    color: root.activeFocus || root.down ? Theme.aqua : Theme.muted
    font.pixelSize: 16
  }
  delegate: ItemDelegate {
    id: option
    required property int index
    width: root.width - 2
    height: 40
    highlighted: root.highlightedIndex === index
    contentItem: Text {
      text: root.textAt(option.index)
      color: root.currentIndex === option.index ? Theme.aqua : Theme.white
      font: root.font
      verticalAlignment: Text.AlignVCenter
      elide: Text.ElideRight
    }
    background: Rectangle { color: option.highlighted ? "#17515b" : "#162125" }
  }
  background: Rectangle {
    radius: 2
    color: "#85070e11"
    border.width: root.visualFocus ? 2 : 1
    border.color: root.activeFocus || root.hovered || root.down ? Theme.aqua : "#657275"
  }
}
