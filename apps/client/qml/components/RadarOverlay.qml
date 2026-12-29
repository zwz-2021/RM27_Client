pragma ComponentBehavior: Bound
import QtQuick
import "RadarLabels.js" as Labels

Item {
  id: layer
  required property var viewModel
  required property var rows
  required property real dpr
  required property bool blueView
  required property var own
  required property var target
  required property var pick
  objectName: "fieldRadarLayer"
  Accessible.id: objectName
  Accessible.role: Accessible.Grouping
  Accessible.name: visible ? "最近雷达落点" : ""

  FontMetrics {
    id: metrics
    font.pixelSize: 12
    font.bold: true
  }
  readonly property int labelHeight: Math.ceil(metrics.height) + 4
  readonly property var pins: arrangePins()

  function projectRows()
  {
    const points = []
    for (const row of rows) {
      const pixel = viewModel.fieldScreenPoint(width, height, row.point)
      if (pixel == null) {
        return []
      }
      const x = Labels.snap(pixel.x, dpr, blueView)
      const y = Labels.snap(pixel.y, dpr, blueView)
      const labelWidth = Math.ceil(metrics.advanceWidth(row.mapLabel)) + 12
      const pin = {x, y, row, w: labelWidth}
      // 两个阵营同点时保留双色，编号独立避让，图标本身不平移。
      for (const other of points) {
        if (other.x === x && other.y === y && other.row.blue !== row.blue) {
          other.shared = true
          pin.shared = true
        }
      }
      points.push(pin)
    }
    return points
  }

  function projectPath()
  {
    const path = []
    for (const point of viewModel.fieldPathPoints) {
      const pixel = viewModel.fieldScreenPoint(width, height, point)
      if (pixel != null) {
        path.push(pixel)
      }
    }
    return path
  }

  function arrangePins()
  {
    if (!visible || width <= 0 || height <= 0) {
      return []
    }
    const boxes = []
    const markerRadiusPx = 20
    const pickRadiusPx = 24
    Labels.reserve(boxes, own, markerRadiusPx)
    Labels.reserve(boxes, target, markerRadiusPx)
    Labels.reserve(boxes, pick, pickRadiusPx)
    return Labels.arrange(projectRows(), boxes, projectPath(), width, height, labelHeight)
  }

  // 全部引线在图标下方，避免遮住相邻机器人的落点。
  Repeater {
    model: layer.pins
    Rectangle {
      id: leader
      required property var modelData
      x: modelData.x
      y: modelData.y - height / 2
      width: modelData.length || 0
      height: 3
      transformOrigin: Item.Left
      rotation: modelData.angle || 0
      antialiasing: true
      color: "#101d32"
      Rectangle {
        anchors.centerIn: parent
        width: parent.width
        height: 1
        color: leader.modelData.row.blue ? "#a5caff" : "#ffacb8"
      }
    }
  }
  Repeater {
    model: layer.pins
    Canvas {
      id: diamond
      required property var modelData
      objectName: "fieldRadarPin" + modelData.row.id
      Accessible.id: objectName
      Accessible.role: Accessible.Graphic
      Accessible.name: "最近雷达 · " + modelData.row.mapLabel
      x: modelData.x - width / 2
      y: modelData.y - height / 2
      width: 24
      height: 24
      smooth: false
      antialiasing: true
      function traceDiamond(context, half)
      {
        const centre = width / 2
        const radius = centre / 2
        context.beginPath()
        context.moveTo(centre, centre - radius)
        context.lineTo(centre + radius, centre)
        context.lineTo(centre, centre + radius)
        if (!half) {
          context.lineTo(centre - radius, centre)
        }
        context.closePath()
      }

      onPaint: {
        const context = getContext("2d")
        context.clearRect(0, 0, width, height)
        traceDiamond(context, false)
        context.lineWidth = 3
        context.strokeStyle = "#091628"
        context.stroke()
        context.fillStyle = modelData.shared || modelData.row.blue ? "#589aff" : "#ff5272"
        context.fill()
        if (modelData.shared) {
          traceDiamond(context, true)
          context.fillStyle = "#ff5272"
          context.fill()
        }
      }
    }
  }
  Repeater {
    model: layer.pins
    Rectangle {
      id: tag
      required property var modelData
      readonly property var box: modelData.box
      visible: !!box
      x: box ? box.left : 0
      y: box ? box.top : 0
      width: modelData.w
      height: layer.labelHeight
      radius: 4
      color: modelData.row.blue ? "#122b51" : "#451c29"
      border.color: modelData.row.blue ? "#a5caff" : "#ffacb8"
      Text {
        objectName: "fieldRadarLabel" + tag.modelData.row.id
        Accessible.id: objectName
        Accessible.role: Accessible.StaticText
        Accessible.name: text
        anchors.centerIn: parent
        font: metrics.font
        color: "#ffffff"
        text: tag.modelData.row.mapLabel
      }
    }
  }
}
