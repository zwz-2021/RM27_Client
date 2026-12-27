import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

RowLayout {
  id: root
  required property ClientViewModel viewModel
  required property FieldRadar radarPanel
  required property bool ready
  required property bool blue

  spacing: 10
  Rectangle {
    implicitWidth: 10
    implicitHeight: 10
    radius: 5
    color: !root.ready ? "#64748b" : root.blue ? "#2563eb" : "#c43337"
  }
  Label {
    id: fieldHeadingLabel
    objectName: "fieldHeading"
    Accessible.id: objectName
    font.pixelSize: 17
    font.bold: true
    text: root.ready ? (root.blue ? "蓝方视角" : "红方视角") + " · ID " + root.viewModel.configuredRobotId
                     : "场地底图"
  }
  Label {
    objectName: "fieldAxes"
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    color: "#475569"
    font.pixelSize: 14
    horizontalAlignment: Text.AlignHCenter
    wrapMode: Text.Wrap
    text: !root.ready ? "" : root.blue ? "原点在右上  ·  X 向左  ·  Y 向下"
                                      : "原点在左下  ·  X 向右  ·  Y 向上"
  }
  Button {
    id: radarButton
    objectName: "fieldRadarButton"
    Accessible.id: objectName
    visible: root.viewModel.fieldRadarEnabled
    Layout.preferredWidth: 128
    Layout.preferredHeight: fieldHeadingLabel.implicitHeight
    text: {
      if (root.radarPanel.showMap) {
        return "最近雷达 · " + root.radarPanel.plottable.length + " 项"
      }
      const status = !root.ready ? "等待身份" : root.radarPanel.received ? "最近八项" : "未收到"
      return "雷达 · " + status
    }
    onClicked: root.radarPanel.open()
    contentItem: Label {
      text: radarButton.text + "  ›"
      font.pixelSize: 13
      font.bold: true
      color: root.radarPanel.showMap ? "#ffffff" : "#164ea8"
      horizontalAlignment: Text.AlignHCenter
      verticalAlignment: Text.AlignVCenter
    }
    background: Rectangle {
      radius: 4
      color: root.radarPanel.showMap ? (radarButton.down ? "#183857" : "#224f83")
                           : radarButton.down ? "#c8daf7" : radarButton.hovered ? "#d6e7ff" : "#e3eeff"
      border.color: radarButton.visualFocus ? "#2563eb" : "#b9d0ef"
    }
  }
  Label {
    objectName: "fieldConnection"
    Accessible.id: objectName
    text: root.viewModel.connectionText
    color: "#475569"
  }
}
