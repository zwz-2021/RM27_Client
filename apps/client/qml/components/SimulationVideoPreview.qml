import QtQuick
import QtMultimedia
import "Theme.js" as Theme

Item {
  id: root
  required property QtObject simulationVideo
  required property bool trusted
  required property int roundNumber
  required property string sourceLabel
  property bool frameForIdentity: false
  property int lastRound: -1
  readonly property bool showingFrame: trusted && frameForIdentity && simulationVideo.hasFrame
  readonly property bool expired: showingFrame && simulationVideo.stale
  readonly property string warning: !trusted ? "身份待核 · 图传未显示"
                                    : expired ? "旧画面 · 图传已过期"
                                    : showingFrame ? ""
                                    : simulationVideo.hasFrame ? "等待当前身份的新画面"
                                    : "尚无视频 · " + simulationVideo.statusText

  // 身份恢复、换局后不重挂旧帧。只在等待时监听控件的下一次交付。
  onTrustedChanged: frameForIdentity = false
  onRoundNumberChanged: {
    if (roundNumber < 0)
      return
    if (lastRound >= 0 && lastRound !== roundNumber)
      frameForIdentity = false
    lastRound = roundNumber
  }
  Connections {
    target: root.trusted && !root.frameForIdentity ? output.videoSink : null
    function onVideoFrameChanged() {
      if (root.simulationVideo.hasFrame)
        root.frameForIdentity = true
    }
  }

  Rectangle {
    objectName: "videoPreviewSurface"
    Accessible.id: objectName
    Accessible.role: Accessible.Graphic
    Accessible.name: root.sourceLabel
    anchors.fill: parent
    color: root.showingFrame ? "black" : "#111923"
    VideoOutput {
      id: output
      objectName: "videoPreviewStatus"
      Accessible.id: objectName
      Accessible.role: Accessible.StaticText
      Accessible.name: root.simulationVideo.statusText
      Accessible.description: root.warning
      anchors.fill: parent
      fillMode: VideoOutput.PreserveAspectFit
    }
    Rectangle {
      objectName: "videoSourceLabel"
      Accessible.id: objectName
      Accessible.role: Accessible.Graphic
      Accessible.name: root.sourceLabel
      anchors.fill: parent
      visible: !root.showingFrame || root.expired
      color: root.expired ? "#83000000" : "#111923"
      border.width: root.expired ? 4 : 0
      border.color: Theme.amber
    }
  }
  Binding {
    target: root.simulationVideo
    property: "videoSink"
    value: output.videoSink
  }
}
