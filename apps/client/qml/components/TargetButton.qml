import QtQuick
import QtQuick.Controls
import "Theme.js" as Theme

GlassButton {
  id: root
  required property string seat
  required property bool blue
  readonly property string task: seat === "infantry" ? "只读辅助屏"
                                 : seat === "heavy" ? "装配与资源" : "战术地图"
  Accessible.description: task
  implicitHeight: 75
  leftPadding: 12
  rightPadding: 7
  contentItem: Item {
    Column {
      anchors.verticalCenter: parent.verticalCenter
      spacing: 2
      Label {
        text: root.text
        color: root.lettering
        font.pixelSize: 18
        font.bold: true
      }
      Label {
        text: root.task
        font.pixelSize: 13
        color: Theme.muted
      }
    }
    Item {
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      width: Math.min(86, parent.width - 76)
      height: 57
      Image {
        anchors.fill: parent
        source: root.seat === "infantry" ? (root.blue ? "../images/blue-soldier.png" : "../images/red-soldier.png")
                : root.seat === "heavy" ? "../images/heavy.png" : ""
        fillMode: Image.PreserveAspectFit
        mipmap: true
      }
      Canvas {
        visible: root.seat === "commander"
        width: 41
        height: 41
        anchors.centerIn: parent
        onPaint: {
          const ctx = getContext("2d")
          ctx.reset()
          ctx.scale(width / 24, height / 24)
          ctx.lineJoin = "round"
          ctx.strokeStyle = "#cfdee0"
          ctx.lineWidth = 1.05
          ctx.beginPath()
          ctx.moveTo(2, 6)
          ctx.lineTo(8, 3)
          ctx.lineTo(16, 6)
          ctx.lineTo(22, 3)
          ctx.lineTo(22, 18)
          ctx.lineTo(16, 21)
          ctx.lineTo(8, 18)
          ctx.lineTo(2, 21)
          ctx.closePath()
          ctx.moveTo(8, 3)
          ctx.lineTo(8, 18)
          ctx.moveTo(16, 6)
          ctx.lineTo(16, 21)
          ctx.moveTo(4, 13)
          ctx.lineTo(6, 11)
          ctx.moveTo(10, 12)
          ctx.lineTo(13, 14)
          ctx.moveTo(18, 11)
          ctx.lineTo(20, 9)
          ctx.stroke()
        }
      }
    }
  }
}
