import QtQuick
import QtQuick.Controls
import "Theme.js" as Theme

Button {
  id: root
  property bool selected: false
  property bool teamOption: false
  property color accent: Theme.aqua
  readonly property bool lit: highlighted || selected
  readonly property color lettering: selected && !teamOption ? "#86faff" : Theme.white

  Accessible.id: objectName
  Accessible.name: text + (selected ? "（已选）" : "")
  implicitWidth: Math.max(72, implicitContentWidth + leftPadding + rightPadding)
  implicitHeight: Math.max(40, implicitContentHeight + topPadding + bottomPadding)
  padding: 6
  font.family: Theme.bodyFont
  font.pixelSize: 15
  font.bold: true
  hoverEnabled: true
  opacity: enabled ? 1 : 0.48

  contentItem: Text {
    text: root.text
    font: root.font
    color: root.lettering
    textFormat: Text.PlainText
    leftPadding: root.teamOption ? 16 : 0
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    Rectangle {
      visible: root.teamOption
      anchors.verticalCenter: parent.verticalCenter
      x: (parent.width - parent.contentWidth - 16) / 2
      width: 8
      height: 8
      rotation: 45
      color: root.accent
    }
  }
  background: Rectangle {
    radius: 2
    border.width: root.visualFocus ? 2 : 1
    border.color: root.visualFocus ? "white" : root.hovered ? "#a1f2ff"
                  : root.lit ? root.accent : "#85b0cacc"
    color: root.down ? "#705ba5af" : root.hovered ? "#60478590"
           : root.lit ? Qt.rgba(root.accent.r, root.accent.g, root.accent.b, root.teamOption ? 0.17 : 0.09)
                      : "#0bdeeaef"
    Rectangle {
      visible: root.lit
      anchors.fill: parent
      anchors.margins: 1
      readonly property color edge: root.accent
      gradient: Gradient {
        GradientStop { position: 0; color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.19) }
        GradientStop { position: 0.28; color: "#13000000" }
        GradientStop { position: 0.7; color: "#26000000" }
        GradientStop { position: 1; color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.28) }
      }
      border.color: Qt.rgba(edge.r, edge.g, edge.b, 0.12)
      border.width: 2
    }
  }
}
