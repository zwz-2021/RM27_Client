import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"

ScrollView {
  id: root
  required property ClientViewModel viewModel
  contentWidth: availableWidth
  clip: true
  readonly property bool wide: availableWidth >= 900

  // 同一份来源说明同时供界面和辅助技术读取。启动失败时不提示修改配置。
  function sourceHint()
  {
    if (viewModel.preview || viewModel.startupError.length > 0) {
      return ""
    }
    if (viewModel.commanderSeat || viewModel.heavySeat) {
      const ids = viewModel.commanderSeat ? "红方编号 6，蓝方编号 106" : "红方编号 1，蓝方编号 101"
      return "\n" + viewModel.seatText + "。在工作台按 F6 查看本机许可，发送前还需满足业务条件。"
        + "\n切换阵营请核对许可并用对应配置重新启动，" + ids + "。"
    }
    if (viewModel.personalConfigPath.length > 0) {
      return "\n可在工作台停止数据源后更改接收机器人，并保存为步兵只读席位。"
    }
    return "\n如需保存步兵只读配置，请复制配置示例到个人 JSON 文件，并通过 --config 打开副本。"
  }

  ColumnLayout {
    width: root.availableWidth
    spacing: 16

    Label {
      objectName: "clientVersion"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      text: "客户端版本 " + Application.version
      wrapMode: Text.WrapAnywhere
    }

    SelfCheckPanel {
      Layout.fillWidth: true
      viewModel: root.viewModel
      wide: root.wide
    }

    Frame {
      Layout.fillWidth: true
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 8
        Label { text: "链路诊断快照"; font.bold: true }
        Label {
          Layout.fillWidth: true
          text: "保存当前状态，或每秒采样一次，共 6 次。两种文件各保留最近一份，均不含地址、报文内容和画面。"
          wrapMode: Text.Wrap
        }
        Button {
          objectName: "saveDiagnosticSnapshotButton"
          text: root.viewModel.snapshotSaving ? "正在保存……" : "保存诊断快照"
          enabled: !root.viewModel.snapshotSaving
          onClicked: root.viewModel.saveDiagnosticSnapshot()
        }
        Button {
          objectName: "saveLinkSeriesButton"
          Accessible.id: objectName
          text: "采集并保存短段"
          enabled: root.viewModel.active && !root.viewModel.preview && !root.viewModel.snapshotSaving
          onClicked: root.viewModel.saveLinkSeries()
        }
        TextArea {
          objectName: "snapshotSaveFeedback"
          Accessible.id: objectName
          Accessible.name: text
          Layout.fillWidth: true
          visible: text.length > 0
          text: root.viewModel.snapshotSaveFeedback
          readOnly: true
          selectByMouse: true
          wrapMode: TextEdit.WrapAnywhere
        }
      }
    }

    VideoDiagnostics {
      Layout.fillWidth: true
      viewModel: root.viewModel
      wide: root.wide
    }

    InfoCard {
      Layout.fillWidth: true
      heading: "当前模式与来源"
      value: root.viewModel.modeText
      objectName: "sourceDescription"
      Accessible.id: objectName
      Accessible.name: description
      description: root.viewModel.sourceText + root.sourceHint()
    }
    Frame {
      Layout.fillWidth: true
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 12
        Label { text: "本次运行日志"; font.bold: true }
        Label {
          objectName: "logWriteError"
          Accessible.id: objectName
          Accessible.name: text
          Layout.fillWidth: true
          visible: root.viewModel.logWriteError.length > 0
          text: root.viewModel.logWriteError + "\n请检查磁盘空间和写入权限，修复后重启客户端恢复记录。"
          textFormat: Text.PlainText
          wrapMode: Text.WrapAnywhere
          color: "#b42318"
        }
        TextArea {
          Layout.fillWidth: true
          text: root.viewModel.logPath
          readOnly: true
          selectByMouse: true
          wrapMode: TextEdit.WrapAnywhere
        }
        Label {
          Layout.fillWidth: true
          text: "JSONL 记录启停和连接变化。本次最多 3 卷，每卷 4 MiB。收集上方文件及同名 .1、.2，按 part 从小到大读取。"
          color: "#526078"
          wrapMode: Text.Wrap
        }
      }
    }
    InfoCard {
      Layout.fillWidth: true
      heading: "最近诊断"
      Accessible.id: "recentDiagnostic"
      Accessible.name: description
      description: root.viewModel.diagnosticText.length > 0
        ? root.viewModel.diagnosticText : "暂无诊断。数据接收情况请查看工作台中的逐消息状态。"
    }
  }
}
