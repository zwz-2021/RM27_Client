import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property QtObject indicators
  readonly property bool wide: width >= 942
  Layout.fillWidth: true
  spacing: 14

  // 接收、组帧、解码、交付各自使用同一份自检结论。速率为零时仍展示。
  component Stage: Rectangle {
    id: stage
    required property string stageId
    required property string rate
    required property string rateId
    readonly property var check: root.viewModel.selfCheckRows.find(row => row.id === stageId)
    readonly property color ink: check?.state === "ready" ? Theme.aqua
                                 : check?.state === "stopped" ? Theme.muted : Theme.amber
    Layout.fillWidth: true
    Layout.fillHeight: true
    Layout.preferredWidth: 1
    implicitHeight: fields.implicitHeight + 24
    color: "#3d080c10"
    Rectangle { width: parent.width; height: 2; color: stage.ink }
    ColumnLayout {
      id: fields
      x: 12
      y: 12
      width: parent.width - 24
      spacing: 6
      TaskValue {
        caption: stage.check?.label ?? "图传"
        value: stage.check?.stateText ?? "等待同步"
        ink: stage.ink
      }
      TaskText {
        objectName: stage.rateId
        visible: !!text
        text: stage.rate
        font.pixelSize: 14
      }
      TaskText {
        text: stage.check?.reason ?? ""
        color: Theme.muted
        font.pixelSize: 14
      }
    }
  }

  component Reading: TaskText {
    visible: !!text
    wrapMode: Text.Wrap
    font.pixelSize: 14
  }

  TaskText {
    text: "MQTT " + root.indicators.brokerText + "　·　订阅 " + root.indicators.subscriptionText
          + "　　" + root.indicators.videoText
    color: root.indicators.videoLive ? Theme.white : Theme.amber
    font.bold: true
  }
  GridLayout {
    Layout.fillWidth: true
    columns: root.wide ? 4 : 2
    uniformCellWidths: true
    columnSpacing: 10
    rowSpacing: 10
    Stage {
      stageId: "udp"
      rateId: "udpPacketRateLabel"
      rate: root.viewModel.udpPacketRateText
    }
    Stage {
      stageId: "assembly"
      rateId: "udpFrameRateLabel"
      rate: root.viewModel.udpFrameRateText
    }
    Stage {
      stageId: "decode"
      rateId: "videoDecodeRateLabel"
      rate: root.viewModel.videoDecodeRateText
    }
    Stage {
      stageId: "delivery"
      rateId: "videoPresentationRateLabel"
      rate: root.viewModel.videoPresentationRateText
    }
  }

  GridLayout {
    Layout.fillWidth: true
    columns: root.wide ? 2 : 1
    uniformCellWidths: true
    columnSpacing: 30
    rowSpacing: 14
    ColumnLayout {
      Layout.fillWidth: true
      Layout.alignment: Qt.AlignTop
      spacing: 8
      TaskText { text: "本机收包"; font.bold: true; font.pixelSize: 17 }
      Reading { objectName: "udpBindingLabel"; text: root.viewModel.udpBindingText }
      Reading { objectName: "udpPacketAgeLabel"; text: root.viewModel.udpPacketAgeText }
      Reading { objectName: "udpCountersLabel"; text: root.viewModel.udpCountersText }
      Reading { objectName: "udpHeaderLabel"; text: root.viewModel.udpHeaderText }
    }
    ColumnLayout {
      Layout.fillWidth: true
      Layout.alignment: Qt.AlignTop
      spacing: 8
      TaskText { text: "帧与画面"; font.bold: true; font.pixelSize: 17 }
      Reading { objectName: "udpAssemblyLabel"; text: root.viewModel.udpAssemblyText }
      Reading { objectName: "udpLastFrameLabel"; text: root.viewModel.udpLastFrameText }
      Reading { objectName: "videoDecodeLabel"; text: root.viewModel.videoDecodeText }
    }
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  Reading { objectName: "videoLogistics"; text: root.viewModel.videoLogisticsText }
  Reading {
    color: Theme.muted
    text: "交付只计新帧首次到达控件。本机收包间隔不能推算端到端时延，屏幕刷新率需现场核实。"
  }
}
