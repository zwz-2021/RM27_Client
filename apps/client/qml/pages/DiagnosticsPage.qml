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

  ColumnLayout {
    width: root.availableWidth
    spacing: 16

    Frame {
      Layout.fillWidth: true
      visible: root.viewModel.selfCheckRows.length > 0
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 12
        Label {
          objectName: "selfcheck_heading"
          text: (root.viewModel.commanderSeat ? "指挥" : root.viewModel.heavySeat ? "重装" : "步兵")
                + "本机接收自检"
          font.bold: true
          font.pixelSize: 18
        }
        Label {
          objectName: "selfCheckSummary"
          Layout.fillWidth: true
          text: root.viewModel.selfCheckSummary
          wrapMode: Text.Wrap
        }
        Label {
          Layout.fillWidth: true
          text: root.viewModel.commanderSeat
            ? "按空中系统编号核对身份、电源管理、图传和主控，时效 3 秒。接入编号不能证明设备上场或获得控制权限。"
            : root.viewModel.heavySeat
            ? "身份和模块状态按本机 3 秒时效更新。42 mm 测速、安装权限和实际安装结果分别核对。"
            : "自动随本会话更新。模块与身份采用本机 3 秒时效，视频采用 1 秒时效；这些是软件诊断门槛。"
          color: "#526078"
          wrapMode: Text.Wrap
        }
        GridLayout {
          Layout.fillWidth: true
          columns: root.availableWidth >= 900 ? 2 : 1
          columnSpacing: 24
          rowSpacing: 10
          Repeater {
            model: root.viewModel.selfCheckRows
            delegate: Label {
              required property var modelData
              objectName: "selfcheck_" + modelData.id
              Layout.fillWidth: true
              Layout.alignment: Qt.AlignTop
              text: modelData.text
              wrapMode: Text.Wrap
              color: modelData.state === "error" ? "#b42318"
                : modelData.state === "stale" ? "#9a6700"
                : modelData.state === "ready" ? "#17603a" : "#526078"
            }
          }
        }
      }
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
          text: "保存当前 MQTT 和视频链路状态；每次替换同一个 JSON 文件。"
          wrapMode: Text.Wrap
        }
        Button {
          objectName: "saveDiagnosticSnapshotButton"
          text: root.viewModel.snapshotSaving ? "正在保存……" : "保存诊断快照"
          enabled: !root.viewModel.snapshotSaving
          onClicked: root.viewModel.saveDiagnosticSnapshot()
        }
        TextArea {
          objectName: "snapshotSaveFeedback"
          Layout.fillWidth: true
          visible: text.length > 0
          text: root.viewModel.snapshotSaveFeedback
          readOnly: true
          selectByMouse: true
          wrapMode: TextEdit.WrapAnywhere
        }
      }
    }

    Frame {
      Layout.fillWidth: true
      visible: root.viewModel.videoReception
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 8
        Label { text: "图传 UDP 收包"; font.bold: true }
        Label {
          objectName: "udpBindingLabel"
          Layout.fillWidth: true
          text: root.viewModel.udpBindingText
          wrapMode: Text.WrapAnywhere
        }
        Label {
          objectName: "udpCountersLabel"
          Layout.fillWidth: true
          text: root.viewModel.udpCountersText
          wrapMode: Text.Wrap
        }
        GridLayout {
          Layout.fillWidth: true
          visible: packetRate.text.length > 0 || frameRate.text.length > 0
          columns: root.availableWidth >= 900 ? 4 : 2
          columnSpacing: 16
          rowSpacing: 8
          Label {
            id: packetRate
            objectName: "udpPacketRateLabel"
            text: root.viewModel.udpPacketRateText
            visible: text.length > 0
            Layout.fillWidth: true
            wrapMode: Text.Wrap
          }
          Label {
            id: frameRate
            objectName: "udpFrameRateLabel"
            text: root.viewModel.udpFrameRateText
            visible: text.length > 0
            Layout.fillWidth: true
            wrapMode: Text.Wrap
          }
          Label {
            objectName: "videoDecodeRateLabel"
            text: root.viewModel.videoDecodeRateText
            visible: text.length > 0
            Layout.fillWidth: true
            wrapMode: Text.Wrap
          }
          Label {
            objectName: "videoPresentationRateLabel"
            text: root.viewModel.videoPresentationRateText
            visible: text.length > 0
            Layout.fillWidth: true
            wrapMode: Text.Wrap
          }
        }
        Label {
          Layout.fillWidth: true
          visible: root.viewModel.videoPresentationRateText.length > 0
          text: "控件交付统计首次交给视频控件的新帧；切页后继续交付，不代表物理屏幕刷新率。"
          color: "#526078"
          wrapMode: Text.Wrap
        }
        Label {
          objectName: "udpPacketAgeLabel"
          Layout.fillWidth: true
          text: root.viewModel.udpPacketAgeText
          visible: text.length > 0
          wrapMode: Text.Wrap
        }
        Label {
          objectName: "udpHeaderLabel"
          Layout.fillWidth: true
          text: root.viewModel.udpHeaderText
          wrapMode: Text.WrapAnywhere
        }
        Label {
          objectName: "udpAssemblyLabel"
          Layout.fillWidth: true
          text: root.viewModel.udpAssemblyText
          wrapMode: Text.Wrap
        }
        Label {
          objectName: "udpLastFrameLabel"
          Layout.fillWidth: true
          text: root.viewModel.udpLastFrameText
          visible: text.length > 0
          wrapMode: Text.WrapAnywhere
        }
        Label {
          objectName: "videoDecodeLabel"
          Layout.fillWidth: true
          text: root.viewModel.videoDecodeText
          visible: text.length > 0
          wrapMode: Text.WrapAnywhere
        }
      }
    }
    InfoCard {
      Layout.fillWidth: true
      heading: "当前模式与来源"
      value: root.viewModel.modeText
      objectName: "sourceDescription"
      Accessible.name: description
      description: root.viewModel.sourceText + (root.viewModel.preview || root.viewModel.startupError.length > 0 ? ""
        : root.viewModel.commanderSeat
          ? "\n指挥席只读。切换阵营请用对应的指挥席配置重新启动，红方编号 6，蓝方编号 106。"
        : (root.viewModel.personalConfigPath.length > 0
          ? "\n可在工作台停止数据源后更改接收机器人，并保存为步兵只读席位。"
          : "\n如需保存步兵只读配置，请复制配置示例到个人 JSON 文件，并通过 --config 打开副本。"))
    }
    Frame {
      Layout.fillWidth: true
      padding: 20
      ColumnLayout {
        anchors.fill: parent
        spacing: 12
        Label { text: "本次运行日志"; font.bold: true }
        TextArea {
          Layout.fillWidth: true
          text: root.viewModel.logPath
          readOnly: true
          selectByMouse: true
          wrapMode: TextEdit.WrapAnywhere
        }
        Label {
          Layout.fillWidth: true
          text: "JSONL 记录启动、数据源状态变化和退出，每次启动使用独立文件。"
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
