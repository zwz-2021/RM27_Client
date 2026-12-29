import QtQuick
import "Theme.js" as Theme

Item {
  id: layer
  required property real dpr
  required property int robotId
  property bool sentry: false
  property bool miniature: false
  property bool drafting: false
  property string draftGlyph: ""
  property bool blue: false
  required property var ownPose
  required property var targetPixel
  required property var pickPixel
  required property string glyphText
  readonly property color targetInk: Theme.amber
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
      anchors.centerIn: parent
      width: layer.miniature ? 11 : 27
      height: width
      rotation: 45
      color: "#5c3912"
      border.width: layer.miniature ? 2 : 3
      border.color: layer.targetInk
      Rectangle {
        anchors.centerIn: parent
        visible: !glyph.visible
        width: layer.miniature ? 3 : 7
        height: width
        radius: width / 2
        color: layer.targetInk
      }
    }
    Text {
      id: glyph
      visible: !layer.miniature && text.length > 0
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
    readonly property color teamColor: layer.blue ? Theme.blue : Theme.red
    objectName: "fieldOwnMarker"
    Accessible.id: objectName
    Accessible.role: Accessible.Graphic
    Accessible.name: visible ? (layer.sentry ? "己方哨兵 · ID " : "本机位置 · ID ") + layer.robotId
                               + (hasHeading ? " · 有朝向" : " · 未提供朝向") : ""
    pixel: layer.ownPose.centre
    dpr: layer.dpr
    readonly property bool hasHeading: layer.ownPose.rotation !== undefined

    Rectangle {
      anchors.centerIn: parent
      width: layer.miniature ? 18 : 37
      height: width
      radius: width / 2
      color: "#071b2c"
      border.width: layer.miniature ? 1 : 3
      border.color: layer.miniature ? "#93c9d0" : ownMarker.teamColor
      Rectangle {
        anchors.centerIn: parent
        visible: layer.miniature || !ownMarker.hasHeading
        width: 12
        height: width
        radius: width / 2
        color: ownMarker.teamColor
      }
    }

    Rectangle {
      visible: layer.sentry && layer.width >= 465
      width: nameLabel.implicitWidth + 14
      height: 26
      x: ownMarker.x + ownMarker.width + width < layer.width ? ownMarker.width + 4 : -width - 4
      y: Math.max(-ownMarker.y, Math.min(7, layer.height - height - ownMarker.y))
      radius: 2
      color: "#e407131f"
      MapText {
        id: nameLabel
        anchors.centerIn: parent
        text: "哨兵 " + layer.robotId
        font.bold: true
        font.pixelSize: 14
      }
    }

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
        const base = layer.miniature ? -8 : 11
        const span = layer.miniature ? 7.5 : 10
        ctx.moveTo(0, layer.miniature ? -18.5 : -14)
        ctx.lineTo(span, base)
        ctx.lineTo(0, layer.miniature ? -10 : 6)
        ctx.lineTo(-span, base)
        ctx.closePath()
        ctx.lineJoin = "round"
        ctx.lineWidth = 2
        ctx.strokeStyle = "#071b2c"
        ctx.stroke()
        ctx.fillStyle = layer.miniature ? "#ecfcff" : ownMarker.teamColor
        ctx.fill()
        ctx.restore()
      }
    }
  }

  Marker {
    id: selection
    objectName: "fieldPick"
    pixel: layer.pickPixel
    dpr: layer.dpr
    width: 48

    Text {
      visible: layer.drafting && !!layer.draftGlyph
      text: layer.draftGlyph
      // 字母放在虚线旁边。同点时保留实收图标，靠边时换到图内一侧。
      x: selection.x + selection.width + width > layer.width ? -width : selection.width
      y: selection.y < 0 ? 24 : 3
      font.family: Theme.numberFont
      font.pixelSize: 20
      font.bold: true
      style: Text.Outline
      styleColor: "#06141c"
      color: Theme.white
    }

    // 浏览用十字圈，编辑用空心虚线菱形。同点时仍能看到实收图标。
    Canvas {
      readonly property bool draft: layer.drafting
      onDraftChanged: requestPaint()
      anchors.fill: parent
      smooth: false
      antialiasing: true
      onPaint: {
        const ctx = getContext("2d")
        ctx.clearRect(0, 0, width, height)
        ctx.save()
        ctx.translate(width / 2, height / 2)
        ctx.beginPath()
        for (let i = 0; i < 4; ++i) {
          if (draft) {
            for (let offset = 0; offset < 22; offset += 5.5) {
              ctx.moveTo(22 - offset, offset)
              ctx.lineTo(18.5 - offset, offset + 3.5)
            }
          } else {
            ctx.moveTo(11, 0)
            ctx.lineTo(24, 0)
            ctx.moveTo(18 * Math.cos(0.15), 18 * Math.sin(0.15))
            ctx.arc(0, 0, 18, 0.15, Math.PI / 2 - 0.15)
          }
          ctx.rotate(Math.PI / 2)
        }
        ctx.lineWidth = 4
        ctx.strokeStyle = "#07131f"
        ctx.stroke()
        ctx.lineWidth = 2
        ctx.strokeStyle = "#ffffff"
        ctx.stroke()
        ctx.restore()
      }
    }
  }
}
