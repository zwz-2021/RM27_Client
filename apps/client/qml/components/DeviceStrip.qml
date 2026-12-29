import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "Theme.js" as Theme

Rectangle {
  id: root
  required property ClientViewModel viewModel
  required property QtObject video
  required property real hudScale
  readonly property alias linkText: link.text
  readonly property alias videoText: camera.text
  signal showDetails()

  // 同源的工作台列表只在可见字段变化时更新，不按每帧遍历接收时间。
  readonly property var topics: viewModel.visibleTopicRows
  readonly property int subscribed: topics.filter(row => row.subscription === "granted").length
  readonly property bool online: viewModel.sessionReading.connection === "connected"
  readonly property bool videoLive: !!video && video.showingFrame && !video.expired
  readonly property real sizeFactor: Math.max(1, hudScale)
  width: devices.implicitWidth
  height: devices.implicitHeight
  color: "#42131719"
  radius: 3

  component Device: Button {
    id: button
    required property string glyph
    property bool good: true
    readonly property color tint: !good ? Theme.amber : glyph === "gear" ? Theme.white : "#75ffce"
    Accessible.id: objectName
    Accessible.name: text
    Accessible.description: "按 P 查看运行信息"
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    width: Math.round(30 * root.sizeFactor)
    height: Math.round(28 * root.sizeFactor)
    padding: Math.round(4 * root.sizeFactor)
    onClicked: root.showDetails()
    onTintChanged: drawing?.requestPaint()
    background: Rectangle {
      color: button.down ? "#aa176676" : button.hovered ? "#88405156" : "transparent"
      border.width: button.visualFocus ? 2 : 0
      border.color: Theme.aqua
      radius: 2
    }
    contentItem: Canvas {
      id: drawing
      // 使用预览稿的 24 格轮廓。描暗边后再上色，强光图传下保留识别度。
      function outline(ctx) {
        ctx.beginPath()
        if (button.glyph === "link") {
          ctx.roundedRect(2, 4, 20, 13, 1.5, 1.5)
          ctx.moveTo(8, 20)
          ctx.lineTo(16, 20)
          ctx.moveTo(12, 17)
          ctx.lineTo(12, 20)
          if (button.good) {
            ctx.moveTo(7, 11)
            ctx.lineTo(10, 14)
            ctx.lineTo(16, 8)
          }
        } else if (button.glyph === "video") {
          ctx.roundedRect(2, 6, 14, 12, 2, 2)
          ctx.moveTo(16, 10)
          ctx.lineTo(22, 7)
          ctx.lineTo(22, 17)
          ctx.lineTo(16, 14)
          ctx.closePath()
        } else {
          const gear = [[9,4],[9.7,2],[14.3,2],[15,4],[17,5.3],[19.2,4.8],[21.5,8.8],
                        [19.9,10.4],[19.9,13.6],[21.5,15.2],[19.2,19.2],[17,18.7],[15,20],
                        [14.3,22],[9.7,22],[9,20],[7,18.7],[4.8,19.2],[2.5,15.2],[4.1,13.6],
                        [4.1,10.4],[2.5,8.8],[4.8,4.8],[7,5.3]]
          ctx.moveTo(9, 4)
          for (const point of gear)
            ctx.lineTo(point[0], point[1])
          ctx.closePath()
          ctx.moveTo(15.5, 12)
          ctx.arc(12, 12, 3.5, 0, Math.PI * 2)
        }
        if (!button.good) {
          ctx.moveTo(3, 2)
          ctx.lineTo(21, 22)
        }
      }
      onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.translate((width - height) / 2, 0)
        ctx.scale(height / 24, height / 24)
        ctx.lineJoin = "round"
        ctx.lineCap = "round"
        outline(ctx)
        ctx.strokeStyle = "#cf080e10"
        ctx.lineWidth = 3.6
        ctx.stroke()
        ctx.strokeStyle = button.tint
        ctx.lineWidth = 1.8
        ctx.stroke()
      }
    }
    Label {
      visible: root.enabled && (button.hovered || (button.visualFocus && !hover.hovered))
      // 优先借用图标左侧的空白，窄窗移到队列下方，不压住基地和前哨。
      readonly property bool inHeader: root.x - root.parent.width / 2 - 165 * root.hudScale >= width
      anchors.top: parent.top
      anchors.topMargin: inHeader ? 0 : Math.ceil(122 * root.hudScale + 60)
      anchors.right: parent.right
      anchors.rightMargin: button.x + button.width - (inHeader ? -6 : root.width)
      width: Math.min(implicitWidth, 340)
      padding: 4
      leftPadding: 9
      rightPadding: 9
      text: button.text
      color: Theme.white
      font.family: Theme.bodyFont
      font.pixelSize: 14
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      background: Rectangle { color: "#f00d1013"; border.color: "#65777a"; radius: 3 }
    }
  }

  HoverHandler { id: hover }
  Row {
    id: devices
    Device {
      id: link
      objectName: "linkIndicator"
      glyph: "link"
      good: root.online && root.topics.length > 0 && root.subscribed === root.topics.length
      text: "MQTT " + (root.online ? "在线" : root.viewModel.connectionText)
            + " · 订阅 " + root.subscribed + "/" + root.topics.length
    }
    Device {
      id: camera
      objectName: "videoIndicator"
      glyph: "video"
      good: root.videoLive
      text: !root.video ? "图传未启用"
            : root.videoLive ? "图传更新 · " + root.video.sourceLabel
            : root.video.warning
    }
    Device {
      objectName: "settingsButton"
      glyph: "gear"
      text: "运行信息 · P"
    }
  }
}
