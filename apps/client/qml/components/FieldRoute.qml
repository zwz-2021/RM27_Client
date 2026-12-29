import QtQuick

Canvas {
  id: route
  required property var viewModel
  required property rect field
  property bool miniature: false
  objectName: "fieldPathOverlay"
  Accessible.id: objectName
  Accessible.role: Accessible.Graphic
  Accessible.name: visible ? "最近路径 · 起点和 49 个路径点" : ""
  readonly property color ink: miniature ? "#69f1e6" : "#f49bff"
  readonly property color outline: "#210f33"
  antialiasing: true
  smooth: false
  onVisibleChanged: redraw()
  onAvailableChanged: redraw()
  onWidthChanged: redraw()
  onHeightChanged: redraw()
  Connections {
    target: route.viewModel
    function onFieldPathPointsChanged()
    {
      route.redraw()
    }
    function onFieldViewChanged()
    {
      route.redraw()
    }
  }

  function redraw()
  {
    if (available && visible) {
      requestPaint()
    }
  }

  // P-004 增量已在业务层相对同一起点还原为米。任一点不能投影时不画残段。
  function projectRoute()
  {
    const pixels = []
    for (const metres of viewModel.fieldPathPoints) {
      const pixel = viewModel.fieldScreenPoint(width, height, metres)
      if (pixel == null) {
        return []
      }
      pixels.push(pixel)
    }
    return pixels
  }

  function paintStart(context, centre, radiusPx, color)
  {
    context.beginPath()
    context.arc(centre.x, centre.y, radiusPx, 0, 2 * Math.PI)
    context.fillStyle = color
    context.fill()
  }

  function paintRoute(context, pixels)
  {
    const start = pixels[0]
    // 起点描边放在线段下方，后续折返经过起点时不能被截断。
    paintStart(context, start, miniature ? 3 : 6, outline)
    context.lineJoin = "round"
    context.lineCap = "round"
    context.beginPath()
    context.moveTo(start.x, start.y)
    for (let i = 1; i < pixels.length; ++i) {
      context.lineTo(pixels[i].x, pixels[i].y)
    }
    context.lineWidth = miniature ? 3 : 5
    context.strokeStyle = outline
    context.stroke()
    context.lineWidth = miniature ? 1.6 : 2.5
    context.strokeStyle = ink
    context.stroke()
    // 49 对增量全零也要留下起点。
    paintStart(context, start, miniature ? 2 : 4.5, ink)
  }

  onPaint: {
    const context = getContext("2d")
    context.clearRect(0, 0, width, height)
    const pixels = visible ? projectRoute() : []
    if (pixels.length === 0) {
      return
    }
    context.save()
    context.beginPath()
    context.rect(field.x, field.y, field.width, field.height)
    context.clip()
    paintRoute(context, pixels)
    context.restore()
  }
}
