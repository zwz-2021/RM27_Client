import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "../components"
import "../components/Theme.js" as Theme

Item {
  id: root
  required property ClientViewModel viewModel
  required property QtObject simulationVideo
  required property int footerHeight
  readonly property real hudScale: Math.min(1.6, Math.max(0.84, Math.min(width / 1280, height / 720)))
  readonly property int topHeight: Math.ceil(122 * hudScale)

  // 工作台生命周期内只有这一处绑定播放端，开关运行信息不改变视频的接收和解码。
  Loader {
    anchors.fill: parent
    active: root.simulationVideo !== null && root.viewModel.videoReception
    sourceComponent: SimulationVideoPreview {
      simulationVideo: root.simulationVideo
      sourceLabel: (root.viewModel.commanderSeat ? "指挥席收到的图传 · " : "")
                   + root.simulationVideo.sourceLabel
    }
  }

  Rectangle {
    width: parent.width
    height: root.topHeight + 28
    gradient: Gradient {
      GradientStop { position: 0; color: "#94000000" }
      GradientStop { position: 0.52; color: "#53000000" }
      GradientStop { position: 1; color: "transparent" }
    }
  }
  Item {
    anchors.horizontalCenter: parent.horizontalCenter
    width: Math.min(1280, root.width / root.hudScale)
    height: 122
    scale: root.hudScale
    transformOrigin: Item.Top

    MatchClock {
      anchors.horizontalCenter: parent.horizontalCenter
      viewModel: root.viewModel
    }
    Repeater {
      model: 2
      delegate: MatchWing {
        required property int index
        blue: index === 1
        units: root.viewModel.unitsReading
        width: parent.width / 2 - 105
        x: blue ? parent.width - width : 0
      }
    }
  }

  Label {
    objectName: "sessionNotices"
    Accessible.id: objectName
    readonly property var important: root.viewModel.sessionNotices.filter(row =>
                                     row.warning && row.key !== "paused" && row.key !== "game")
    anchors.horizontalCenter: parent.horizontalCenter
    y: root.topHeight + 4
    visible: text.length > 0
    width: Math.min(implicitWidth, root.width - 60)
    text: root.viewModel.startupError ? "启动异常 · 按 P 查看原因"
          : important.length ? important[0].text : root.viewModel.logWriteError ? "日志已停写 · 按 P 查看原因" : ""
    padding: 6
    color: Theme.amber
    font.pixelSize: 15
    font.bold: true
    horizontalAlignment: Text.AlignHCenter
    wrapMode: Text.Wrap
    background: Rectangle { color: "#df151818"; border.color: "#8dffcf71" }
  }
}
