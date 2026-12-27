import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
  required property bool wide

  visible: root.viewModel.videoReception
  padding: 20

  // 空串表示当前链路无此读数。显式的零速率仍要显示。
  component MetricLabel: Label {
    Layout.fillWidth: true
    visible: text.length > 0
    wrapMode: Text.Wrap
  }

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
      columns: root.wide ? 4 : 2
      columnSpacing: 16
      rowSpacing: 8
      MetricLabel {
        id: packetRate
        objectName: "udpPacketRateLabel"
        text: root.viewModel.udpPacketRateText
      }
      MetricLabel {
        id: frameRate
        objectName: "udpFrameRateLabel"
        text: root.viewModel.udpFrameRateText
      }
      MetricLabel {
        objectName: "videoDecodeRateLabel"
        text: root.viewModel.videoDecodeRateText
      }
      MetricLabel {
        objectName: "videoPresentationRateLabel"
        text: root.viewModel.videoPresentationRateText
      }
    }
    Label {
      Layout.fillWidth: true
      visible: root.viewModel.videoPresentationRateText.length > 0
      text: "控件交付统计首次交给视频控件的新帧；切页后继续交付，不代表物理屏幕刷新率。"
      color: "#526078"
      wrapMode: Text.Wrap
    }
    MetricLabel {
      objectName: "udpPacketAgeLabel"
      text: root.viewModel.udpPacketAgeText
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
    MetricLabel {
      objectName: "udpLastFrameLabel"
      text: root.viewModel.udpLastFrameText
      wrapMode: Text.WrapAnywhere
    }
    MetricLabel {
      objectName: "videoDecodeLabel"
      text: root.viewModel.videoDecodeText
      wrapMode: Text.WrapAnywhere
    }
  }
}
