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
  readonly property var session: viewModel.sessionReading

  function sourceHint()
  {
    if (viewModel.preview)
      return ""
    return "\n" + viewModel.seatText + "。切换环境、阵营或对象请点「断开并重选」。"
      + "\n选机页的高级设置只修改本环境和本编号的设置。"
  }

  function identityText()
  {
    const expected = "接入编号 " + session.configuredRobotId + "   ·   "
    switch (session.identity) {
    case "matched": return expected + "实收 " + session.reportedRobotId + "，身份一致"
    case "mismatch": return expected + "实收 " + session.reportedRobotId + "，身份不符，已阻止发送"
    case "missing_id": return expected + "实收报文缺少编号"
    case "stale": return expected + "实收身份已过期"
    default: return expected + "等待实收身份"
    }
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

    Frame {
      Layout.fillWidth: true
      visible: !root.viewModel.preview
      padding: 16
      ColumnLayout {
        anchors.fill: parent
        spacing: 6
        Label {
          Layout.fillWidth: true
          objectName: "accessIdentity"
          Accessible.id: objectName
          text: root.identityText()
          font.bold: true
          color: root.session.identity === "matched" ? "#17243b" : "#9a3412"
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          text: root.viewModel.infantrySeat ? "步兵只读。控车、性能选择和机关激活由官方端完成。"
            : "以下为本机登记和当前身份检查。发送前还会核对比赛阶段和各项业务条件。"
          wrapMode: Text.Wrap
          color: "#526078"
        }
        Repeater {
          model: root.viewModel.operationPermissions
          delegate: Label {
            required property var modelData
            readonly property string reason: (root.session.accessErrors || {})[modelData.key] ?? ""
            Layout.fillWidth: true
            objectName: "access_" + modelData.key
            Accessible.id: objectName
            text: modelData.title + (modelData.configured ? " · 已登记" : " · 未登记")
              + "    " + (reason || "身份与许可已核对")
            color: modelData.configured && reason ? "#9a3412" : "#334561"
            wrapMode: Text.Wrap
          }
        }
      }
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
