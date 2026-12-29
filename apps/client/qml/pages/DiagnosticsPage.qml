import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"
import "../components/Theme.js" as Theme

SettingsSheet {
  id: root
  required property ClientViewModel viewModel
  title: "运行诊断"
  subtitle: viewModel.modeText + (viewModel.preview ? "" : "　·　" + viewModel.seatText)

  component Caption: TaskText {
    font.pixelSize: 18
    font.bold: true
  }
  component Explanation: TaskText {
    color: Theme.muted
    font.pixelSize: 14
  }
  component CopyText: TextArea {
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    readOnly: true
    selectByMouse: true
    textFormat: TextEdit.PlainText
    wrapMode: TextEdit.WrapAnywhere
    color: Theme.white
    selectionColor: "#145a71"
    selectedTextColor: Theme.white
    font.family: Theme.bodyFont
    font.pixelSize: 14
    padding: 10
    background: Rectangle {
      color: "#7009090a"
      border.color: parent.activeFocus ? Theme.aqua : Theme.rule
      border.width: parent.activeFocus ? 2 : 1
      radius: 2
    }
  }

  TaskText {
    objectName: "diagnosticStartupError"
    visible: !!text
    text: root.viewModel.startupError
    color: Theme.amber
  }
  TaskText {
    objectName: "logWriteError"
    visible: !!root.viewModel.logWriteError
    text: "日志已停写 · " + root.viewModel.logWriteError + "　请检查空间和写入权限，修复后重启客户端。"
    color: Theme.amber
  }
  RowLayout {
    Layout.fillWidth: true
    TaskText {
      objectName: "clientVersion"
      text: "客户端版本  " + Application.version
      font.bold: true
    }
    TaskText {
      Layout.fillWidth: false
      text: root.viewModel.connectionText
      color: root.viewModel.sessionReading.subscriptionsReady ? Theme.aqua : Theme.muted
    }
  }
  TaskText {
    objectName: "sourceDescription"
    text: root.viewModel.sourceText
    color: Theme.muted
  }
  TaskText {
    text: root.viewModel.connectionDetail
    visible: !!text
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }

  GridLayout {
    Layout.fillWidth: true
    columns: width >= 916 ? 2 : 1
    uniformCellWidths: true
    columnSpacing: 28
    rowSpacing: 18
    ColumnLayout {
      Layout.fillWidth: true
      Layout.alignment: Qt.AlignTop
      Layout.preferredWidth: 1
      spacing: 10
      Caption { text: "本次运行日志" }
      CopyText {
        objectName: "clientLogPath"
        text: root.viewModel.logPath || "未提供日志路径"
      }
      Explanation {
        text: "JSONL 记录启停和连接变化，最多 3 卷，每卷 4 MiB。收集同名 .1、.2 文件，按 part 从小到大读取。"
      }
    }
    ColumnLayout {
      Layout.fillWidth: true
      Layout.alignment: Qt.AlignTop
      Layout.preferredWidth: 1
      spacing: 10
      Caption { text: "导出链路状态" }
      Explanation {
        text: "快照保存当前读数，短段每秒采样一次，共 6 次。两种文件在日志目录各保留最新一份，不含地址、报文内容和画面。"
      }
      RowLayout {
        Layout.fillWidth: true
        spacing: 10
        GlassButton {
          objectName: "saveDiagnosticSnapshotButton"
          Layout.fillWidth: true
          text: "保存诊断快照"
          enabled: !root.viewModel.snapshotSaving
          onClicked: root.viewModel.saveDiagnosticSnapshot()
        }
        GlassButton {
          objectName: "saveLinkSeriesButton"
          visible: !root.viewModel.preview
          Layout.fillWidth: true
          text: "采集并保存短段"
          enabled: root.viewModel.active && !root.viewModel.snapshotSaving
          onClicked: root.viewModel.saveLinkSeries()
        }
      }
      CopyText {
        objectName: "snapshotSaveFeedback"
        text: root.viewModel.snapshotSaveFeedback
        visible: !!text
        color: root.viewModel.snapshotSaveFailed ? Theme.amber
               : root.viewModel.snapshotSaving ? Theme.muted : Theme.aqua
      }
    }
  }

  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  Caption { text: "最近诊断" }
  TaskText {
    objectName: "recentDiagnostic"
    text: root.viewModel.diagnosticText || (root.viewModel.preview ? "暂无诊断。"
          : "暂无诊断。可返回设置，在接收自检中查看本席订阅和图传。")
    color: root.viewModel.diagnosticText ? Theme.amber : Theme.muted
  }
}
