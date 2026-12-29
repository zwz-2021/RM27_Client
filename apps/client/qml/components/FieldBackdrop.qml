import QtQuick
import "Theme.js" as Theme

// 规则 §4.1 图 4-1、4-4 的战场轮廓。448 × 240 仅为描图坐标，不能用于判定到区。
// 原点、视角与所有实收点的投影由 FieldProjection 决定，现场校准只需替换这一层。
Canvas {
  id: root
  antialiasing: true
  smooth: true
  onWidthChanged: requestPaint()
  onHeightChanged: requestPaint()
  onAvailableChanged: requestPaint()
  onVisibleChanged: requestPaint()

  function polygon(ctx, points, fill, edge, weight = 0.85)
  {
    ctx.beginPath()
    ctx.moveTo(points[0], points[1])
    for (let i = 2; i < points.length; i += 2) {
      ctx.lineTo(points[i], points[i + 1])
    }
    ctx.closePath()
    ctx.fillStyle = fill
    ctx.fill()
    ctx.lineWidth = weight
    ctx.strokeStyle = edge
    ctx.stroke()
  }

  function halfField(ctx, accent, tint)
  {
    // 梯形高地、装配区、公路和隧道。
    polygon(ctx, [51, 1, 217, 1, 217, 17, 156, 17, 124, 65, 51, 65],
            "#19262e", "#46545b")
    polygon(ctx, [54, 19, 149, 19, 121, 61, 54, 61], "#1d302e", "#5e755a")
    polygon(ctx, [3, 31, 11, 23, 38, 23, 46, 31, 46, 55, 38, 63, 11, 63, 3, 55],
            tint, accent)
    polygon(ctx, [6, 33, 13, 26, 36, 26, 43, 33, 43, 53, 36, 60, 13, 60, 6, 53],
            "#18232e", "#576974")
    ctx.fillStyle = accent
    ctx.fillRect(15, 38, 19, 3)
    ctx.fillRect(15, 45, 13, 3)
    polygon(ctx, [58, 239, 58, 178, 108, 178, 120, 204, 150, 204, 156, 223, 225, 223, 225, 239],
            "#182229", "#45535e")
    polygon(ctx, [82, 206, 122, 206, 122, 238, 82, 238], "#1b2932", "#485962")
    for (let x = 85; x < 122; x += 4) {
      ctx.fillStyle = "#32414b"
      ctx.fillRect(x, 206, 1, 32)
    }
    polygon(ctx, [122, 196, 157, 196, 157, 219, 122, 219], "#24323e", "#516068")
    polygon(ctx, [202, 219, 224, 219, 224, 238, 202, 238], "#25323b", "#516068")
    ctx.fillStyle = "#547281"
    ctx.fillRect(123, 206, 33, 2)
    ctx.fillRect(213, 219, 2, 19)
    // 中央高地外沿、能量机关和资源站。
    polygon(ctx, [150, 99, 203, 23, 211, 27, 161, 101, 161, 141, 174, 178, 163, 181, 150, 143],
            "#2b3742", "#55616a")
    polygon(ctx, [158, 100, 193, 52, 199, 56, 166, 104], "#273631", "#596f50")
    polygon(ctx, [206, 88, 224, 94, 224, 124, 211, 136, 191, 116, 191, 102],
            "#1e2e32", "#50664e")
    polygon(ctx, [193, 109, 209, 98, 224, 106, 224, 120, 205, 129], tint, "#606c77")
    polygon(ctx, [88, 120, 97, 102, 116, 102, 126, 120, 116, 138, 97, 138],
            "#142d2b", "#567656")
    polygon(ctx, [96, 120, 101, 111, 112, 111, 117, 120, 112, 129, 101, 129],
            "#24353c", "#394955")
    // 基地、前哨与补给区。颜色表示阵营，不表示存活或占领情况。
    polygon(ctx, [13, 104, 40, 89, 67, 104, 67, 136, 40, 151, 13, 136], tint, "#44525c")
    ctx.fillStyle = accent
    ctx.fillRect(1, 117, 28, 2)
    ctx.fillRect(1, 122, 28, 2)
    polygon(ctx, [27, 112, 40, 104, 53, 112, 53, 128, 40, 136, 27, 128], tint, accent, 2.5)
    polygon(ctx, [33, 116, 40, 112, 47, 116, 47, 124, 40, 128, 33, 124], "#0f1a22", "#c7d4de", 1.4)
    polygon(ctx, [168, 181, 173, 175, 180, 178, 180, 185, 173, 188], "#1a222b", accent, 1.6)
    polygon(ctx, [1, 188, 43, 188, 52, 194, 52, 239, 1, 239], tint, "#3b4a54")
    ctx.fillStyle = accent
    ctx.fillRect(20, 207, 4, 16)
    ctx.fillRect(14, 213, 16, 4)
  }

  onPaint: {
    const ctx = getContext("2d")
    ctx.save()
    ctx.scale(width / 448, height / 240)
    ctx.fillStyle = "#080f19"
    ctx.fillRect(0, 0, 448, 240)
    polygon(ctx, [136, 103, 203, 17, 269, 17, 300, 89, 312, 103, 312, 137, 245, 223,
                  179, 223, 148, 151, 136, 137], "#16232c", "#374851")
    halfField(ctx, Theme.red, "#45232a")
    ctx.translate(448, 240)
    ctx.rotate(Math.PI)
    halfField(ctx, Theme.blue, "#113651")
    polygon(ctx, [201, 137, 240, 95, 247, 103, 208, 145], "#10161b", "#839493", 1.4)
    ctx.fillStyle = "#768789"
    ctx.fillRect(220, 116, 8, 8)
    ctx.strokeStyle = "#87959f"
    ctx.lineWidth = 1.4
    ctx.strokeRect(0, 0, 448, 240)
    ctx.restore()
  }
}
