import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"
import "../components/Theme.js" as Theme

// 只有开发配置 preview 加载这个页面，不创建连接、视频或比赛操作。
Item {
  id: root
  required property ClientViewModel viewModel
  readonly property alias displaySlot: outputs
  readonly property real zoom: Math.min(1.6, Math.max(1, Math.min(width / 1280, height / 680)))
  signal diagnosticsRequested()

  Image {
    anchors.fill: parent
    source: "qrc:/RM27/Client/images/lobby.png"
    fillMode: Image.PreserveAspectCrop
    clip: true
    opacity: 0.64
  }
  GlassPanel {
    anchors.centerIn: parent
    width: Math.min(900, root.width / scale - 36)
    height: Math.min(root.height / scale - 26, scroll.contentHeight + 36)
    scale: root.zoom
    FocusScroll {
      id: scroll
      anchors.fill: parent
      anchors.margins: 18
      contentHeight: contents.implicitHeight + 8
      ColumnLayout {
        id: contents
        x: 6
        y: 4
        width: parent.width - 16
        spacing: 16
        RowLayout {
          Layout.fillWidth: true
          TaskText {
            text: "离线预览"
            font.pixelSize: 24
            font.bold: true
          }
          GlassButton {
            objectName: "diagnosticsTab"
            text: "运行诊断　P"
            implicitWidth: 148
            onClicked: root.diagnosticsRequested()
          }
        }
        GridLayout {
          Layout.fillWidth: true
          columns: width >= 745 ? 2 : 1
          uniformCellWidths: true
          columnSpacing: 16
          rowSpacing: 12
          ReadingGroup {
            heading: root.viewModel.sourceText
            summaryId: "connectionValue"
            summary: root.viewModel.connectionText
            summaryColor: root.viewModel.active ? Theme.aqua : Theme.muted
            TaskValue { objectName: "heartbeat"; caption: "心跳序号"; value: root.viewModel.sequenceText }
            TaskValue { objectName: "elapsed"; caption: "运行时间"; value: root.viewModel.elapsedText }
            SourceControls { Layout.fillWidth: true; viewModel: root.viewModel }
          }
          ReadingGroup {
            heading: "显示设置"
            ColumnLayout {
              id: outputs
              Layout.fillWidth: true
            }
            TaskText {
              text: "仅使用本地心跳。停止后清空读数，再次启动从零计时。"
              color: Theme.muted
              font.pixelSize: 14
            }
          }
        }
        TaskText {
          objectName: "previewDiagnostic"
          visible: !!text
          text: root.viewModel.startupError || root.viewModel.logWriteError || root.viewModel.diagnosticText
          color: Theme.amber
          maximumLineCount: 3
          elide: Text.ElideRight
          wrapMode: Text.WrapAnywhere
        }
      }
    }
  }
}
