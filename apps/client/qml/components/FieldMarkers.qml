import QtQuick
import "Theme.js" as Theme

Item {
  id: layer
  required property real dpr
  required property int robotId
  property bool miniature: false
  property bool blue: false
  required property var ownPose
  required property var targetPixel
  required property var pickPixel
  required property string glyphText
  readonly property color targetInk: miniature ? Theme.amber : "#ff8448"
  readonly property bool targetVisible: receivedTarget.visible
  readonly property bool pickVisible: selection.visible

  // 三类位置已经投影到同一画布。只对绘制中心取整，不修改原始坐标和点击反算值。
  component Marker: Item {
    required property var pixel
    required property real dpr
    visible: pixel != null
    width: 40
    height: width
    x: visible ? Math.round(pixel.x * dpr) / dpr - width / 2 : 0
    y: visible ? Math.round(pixel.y * dpr) / dpr - height / 2 : 0
  }

  Marker {
    id: receivedTarget
    objectName: "fieldClickOverlay"
    Accessible.id: objectName
    Accessible.role: Accessible.Graphic
    Accessible.name: !visible ? "" : "最近标记 · 地图目标" + (glyph.text ? " · " + glyph.text : "")
    pixel: layer.targetPixel
    dpr: layer.dpr

    Rectangle {
      visible: layer.miniature
      anchors.centerIn: parent
      width: 11
      height: 11
      rotation: 45
      color: "#5c3912"
      border.width: 2
      border.color: layer.targetInk
      Rectangle {
        anchors.centerIn: parent
        width: 3
        height: 3
        color: layer.targetInk
      }
    }
    // 四角避开朝向箭头，同点时仍可区分目标和本机。
    Canvas {
      visible: !layer.miniature
      anchors.fill: parent
      antialiasing: true
      smooth: false
      onPaint: {
        const ctx = getContext("2d")
        ctx.clearRect(0, 0, width, height)
        ctx.beginPath()
        for (const dx of [-1, 1]) {
          for (const dy of [-1, 1]) {
            ctx.moveTo(20 + 13 * dx, 20 + 17 * dy)
            ctx.lineTo(20 + 17 * dx, 20 + 17 * dy)
            ctx.lineTo(20 + 17 * dx, 20 + 13 * dy)
          }
        }
        ctx.lineJoin = "round"
        ctx.lineCap = "round"
        ctx.lineWidth = 5
        ctx.strokeStyle = "#361808"
        ctx.stroke()
        ctx.lineWidth = 3
        ctx.strokeStyle = layer.targetInk
        ctx.stroke()
      }
    }
    Text {
      id: glyph
      visible: !layer.miniature
      anchors.centerIn: parent
      text: layer.glyphText
      font.pixelSize: 14
      font.bold: true
      color: "#fff2de"
      style: Text.Outline
      styleColor: "#361808"
    }
  }

  Marker {
    id: ownMarker
    scale: layer.miniature ? 0.64 : 1
    objectName: "fieldOwnMarker"
    Accessible.id: objectName
    Accessible.role: Accessible.Graphic
    Accessible.name: visible ? "本机位置 · ID " + layer.robotId
                               + (hasHeading ? " · 有朝向" : " · 未提供朝向") : ""
    pixel: layer.ownPose.centre
    dpr: layer.dpr
    readonly property bool hasHeading: layer.ownPose.rotation !== undefined

    // 先旋转路径再绘制，避免对细小的斜向箭头二次采样。
    Canvas {
      id: ownArrow
      anchors.fill: parent
      visible: ownMarker.hasHeading
      readonly property real headingDegrees: ownMarker.hasHeading ? layer.ownPose.rotation : 0
      antialiasing: true
      smooth: false
      onHeadingDegreesChanged: repaint()
      onVisibleChanged: repaint()

      function repaint()
      {
        if (visible) {
          requestPaint()
        }
      }

      onPaint: {
        const ctx = getContext("2d")
        ctx.clearRect(0, 0, width, height)
        ctx.save()
        ctx.translate(width / 2, height / 2)
        ctx.rotate(ownArrow.headingDegrees * Math.PI / 180)
        ctx.beginPath()
        ctx.moveTo(0, -18.5)
        ctx.lineTo(7.5, -8)
        ctx.lineTo(0, -10)
        ctx.lineTo(-7.5, -8)
        ctx.closePath()
        ctx.lineJoin = "round"
        ctx.lineWidth = 2
        ctx.strokeStyle = "#071b2c"
        ctx.stroke()
        ctx.fillStyle = "#ecfcff"
        ctx.fill()
        ctx.restore()
      }
    }
    Rectangle {
      anchors.centerIn: parent
      width: 18
      height: width
      radius: width / 2
      color: "#071b2c"
      border.color: "#93c9d0"
      Rectangle {
        anchors.centerIn: parent
        width: 12
        height: width
        radius: width / 2
        color: layer.miniature ? (layer.blue ? Theme.blue : Theme.red) : "#34e6ee"
      }
    }
  }

  Marker {
    id: selection
    objectName: "fieldPick"
    pixel: layer.pickPixel
    dpr: layer.dpr
    width: 16

    // 只移动画布，圆环和圆心共享物理像素中心。
    Canvas {
      anchors.fill: parent
      smooth: false
      antialiasing: true
      onPaint: {
        const ctx = getContext("2d")
        ctx.clearRect(0, 0, width, height)
        ctx.beginPath()
        ctx.arc(8, 8, 7, 0, 2 * Math.PI)
        ctx.lineWidth = 2
        ctx.strokeStyle = "#ffdc64"
        ctx.stroke()
        ctx.beginPath()
        ctx.arc(8, 8, 2, 0, 2 * Math.PI)
        ctx.fillStyle = "#ffdc64"
        ctx.fill()
      }
    }
  }
}
