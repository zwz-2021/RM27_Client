import QtQuick
import QtQuick.Controls
import QtMultimedia

Item {
  id: root
  required property var simulationVideo
  property string sourceLabel: "本机模拟录屏"

  Rectangle {
    objectName: "videoPreviewSurface"
    Accessible.role: Accessible.Graphic
    Accessible.name: root.sourceLabel
    anchors.fill: parent
    color: "#111923"

    VideoOutput {
      id: output
      anchors.fill: parent
      fillMode: VideoOutput.PreserveAspectFit
    }
  }

  Binding {
    target: root.simulationVideo
    property: "videoSink"
    value: output.videoSink
  }

  Row {
    anchors.verticalCenter: parent.verticalCenter
    anchors.horizontalCenter: parent.horizontalCenter
    visible: root.simulationVideo.statusText !== "正在播放"
    Label {
      id: caption
      objectName: "videoSourceLabel"
      Accessible.id: objectName
      text: root.sourceLabel
      padding: 6
      color: "white"
      background: Rectangle { color: "#1e293b" }
    }
    Label {
      objectName: "videoPreviewStatus"
      text: root.simulationVideo.statusText
      width: Math.max(0, Math.min(implicitWidth, root.width - caption.width - 16))
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      padding: 6
      color: "white"
      background: Rectangle { color: root.simulationVideo.stale ? "#92400e" : "#334155" }
    }
  }
}
