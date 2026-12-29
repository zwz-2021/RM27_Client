import QtQuick
import "Theme.js" as Theme

Rectangle {
  id: root
  required property bool blue
  width: 49
  height: width
  radius: width / 2
  border.color: "#50000000"
  gradient: Gradient {
    GradientStop { position: 0; color: root.blue ? Theme.blue : Theme.red }
    GradientStop { position: 1; color: root.blue ? "#126bb1" : "#c5292c" }
  }

  // 本季通信协议封面的 R 轮廓，坐标同 simulator/server/static/robomaster-r.svg。
  Canvas {
    anchors.centerIn: parent
    width: 80
    height: 80
    scale: 0.34
    onPaint: {
      const ctx = getContext("2d")
      ctx.reset()
      ctx.scale(width / 66.505, height / 65.936)
      ctx.fillStyle = "#ffffff"
      ctx.beginPath()
      ctx.moveTo(65.564, 17.695)
      ctx.bezierCurveTo(65.564, 7.923, 57.641, 0, 47.869, 0)
      ctx.lineTo(3.348, 0)
      ctx.lineTo(11.723, 12.632)
      ctx.lineTo(19.592, 21.249)
      ctx.lineTo(37.601, 21.249)
      ctx.lineTo(29.76, 12.633)
      ctx.lineTo(47.869, 12.633)
      ctx.bezierCurveTo(50.664, 12.633, 52.932, 14.899, 52.932, 17.695)
      ctx.bezierCurveTo(52.932, 20.492, 50.664, 22.758, 47.869, 22.758)
      ctx.lineTo(11.723, 22.758)
      ctx.lineTo(2.934, 54.666)
      ctx.lineTo(0, 56.04)
      ctx.lineTo(18.735, 56.04)
      ctx.lineTo(24.425, 35.39)
      ctx.lineTo(47.869, 35.39)
      ctx.bezierCurveTo(57.641, 35.39, 65.564, 27.468, 65.564, 17.695)
      ctx.closePath()
      ctx.moveTo(66.505, 53.013)
      ctx.lineTo(51.523, 36.549)
      ctx.bezierCurveTo(50.34, 36.777, 49.118, 36.9, 47.87, 36.9)
      ctx.lineTo(33.885, 36.9)
      ctx.lineTo(44.55, 48.578)
      ctx.lineTo(29.674, 48.578)
      ctx.lineTo(64.853, 65.936)
      ctx.lineTo(52.909, 53.013)
      ctx.closePath()
      ctx.fill()
    }
  }
}
