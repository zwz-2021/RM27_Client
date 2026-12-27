import QtQuick

// 底图和所有图层共享画布原点。宽高同时落在整数逻辑像素和整数物理像素上。
Rectangle {
  readonly property real dpr: Screen.devicePixelRatio
  readonly property int stepPx: Number.isInteger(dpr) ? 1 : Number.isInteger(2 * dpr) ? 2 : 4
  readonly property point origin: {
    let left = 0
    let top = 0
    for (let item = parent; item; item = item.parent) {
      left += item.x
      top += item.y
    }
    return Qt.point(left, top)
  }

  function alignedOffset(start, extent, size)
  {
    // 先叠加各层布局偏移，再按显示像素取整，避免底图与路径错开一行。
    const centreOffset = (extent - size) / 2
    return Math.round((start + centreOffset) * dpr) / dpr - start
  }

  width: Math.floor(parent.width / stepPx) * stepPx
  height: Math.floor(parent.height / stepPx) * stepPx
  x: alignedOffset(origin.x, parent.width, width)
  y: alignedOffset(origin.y, parent.height, height)
  color: "#111b2b"
}
