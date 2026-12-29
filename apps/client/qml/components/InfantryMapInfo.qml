import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property FieldRadar radarPanel
  readonly property var position: viewModel.fieldPosition
  readonly property var path: viewModel.fieldPath
  readonly property var target: viewModel.fieldMapClick
  spacing: 12

  component Group: Column {
    property string title
    property color accent: Theme.white
    default property alias lines: content.data
    Layout.fillWidth: true
    spacing: 5
    Rectangle { width: parent.width; height: 1; color: Theme.rule }
    MapText { width: parent.width; text: parent.title; color: parent.accent; font.bold: true }
    Column { id: content; width: parent.width; spacing: 4 }
  }
  component Line: MapText {
    width: parent.width
    color: Theme.muted
    visible: text.length > 0
    font.pixelSize: 14
  }

  RowLayout {
    Layout.fillWidth: true
    MapText { text: "只读地图"; font.bold: true; font.pixelSize: 21 }
    Item { Layout.fillWidth: true }
    MapText { text: "步兵辅助屏"; color: Theme.aqua; font.pixelSize: 14 }
  }
  FocusScroll {
    Layout.fillWidth: true
    Layout.fillHeight: true
    contentHeight: dataColumn.implicitHeight
    ColumnLayout {
      id: dataColumn
      width: parent.width - 10
      spacing: 14
      Group {
        title: "本机 " + root.viewModel.configuredRobotId + "   ·   " + (root.position.state || "等待身份")
        Line {
          text: root.position.state ? "X " + root.position.x + " m    Y " + root.position.y
                                       + " m    朝向 " + root.position.yaw + "°" : ""
        }
        Line { text: root.position.detail || ""; color: Theme.amber }
      }
      Group {
        title: "实收标记   ·   " + (root.target.state || "等待身份")
        accent: Theme.amber
        Line { text: [root.target.kind, root.target.icon].filter(Boolean).join("    ") }
        Line { text: root.target.target ?? ""; color: root.target.badPoint ? Theme.amber : Theme.white }
        Line { text: root.target.scope || "" }
        Line { text: root.target.recipients || ""; color: root.target.badPadding ? Theme.amber : Theme.muted }
      }
      Group {
        title: "最近路径   ·   " + (root.path.state || "等待身份")
        accent: Theme.aqua
        Line { text: root.path.sender ? "发送者 " + root.path.sender + "    " + root.path.intention : "" }
        Line { text: root.path.detail || ""; color: root.path.state === "无法落图" ? Theme.amber : Theme.muted }
      }
      MapText {
        Layout.fillWidth: true
        text: "点图仅在本机查看坐标，返回图传时清除。场地轮廓待实地标定。"
        color: Theme.muted
        font.pixelSize: 14
      }
    }
  }
  RowLayout {
    Layout.fillWidth: true
    visible: root.viewModel.fieldRadarEnabled
    spacing: 8
    GlassButton {
      Layout.fillWidth: true
      Layout.preferredWidth: 1
      objectName: "fieldRadarButton"
      text: "雷达详情"
      onClicked: root.radarPanel.open()
    }
    GlassButton {
      Layout.fillWidth: true
      Layout.preferredWidth: 1
      objectName: "toggleRadarPins"
      enabled: root.radarPanel.plottable.length > 0
      selected: root.radarPanel.showMap
      text: selected ? "隐藏雷达" : enabled ? "显示雷达 " + root.radarPanel.plottable.length
                                        : root.radarPanel.received ? "无有效点" : "暂未收到"
      onClicked: root.radarPanel.showMap = !root.radarPanel.showMap
    }
  }
}
