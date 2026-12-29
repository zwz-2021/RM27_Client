import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

RowLayout {
  id: root
  required property ClientViewModel viewModel
  required property FieldRadar radarPanel
  required property bool ready
  required property bool blue
  Layout.fillWidth: true
  spacing: 12

  TaskText {
    Layout.fillWidth: false
    objectName: "fieldHeading"
    font.pixelSize: 17
    font.bold: true
    color: !root.ready ? Theme.muted : root.blue ? Theme.blue : Theme.red
    text: !root.ready ? "场地示意" : root.blue ? "蓝方视角" : "红方视角"
  }
  TaskText {
    objectName: "fieldAxes"
    color: Theme.muted
    font.pixelSize: 14
    text: !root.ready ? root.viewModel.connectionText : root.blue ? "右上原点　X 向左　Y 向下"
                                                              : "左下原点　X 向右　Y 向上"
  }
  GlassButton {
    objectName: "detailRadarButton"
    visible: root.viewModel.fieldRadarEnabled
    implicitWidth: 143
    selected: root.radarPanel.showMap
    text: root.radarPanel.showMap ? "雷达落点　" + root.radarPanel.plottable.length + " 项"
          : root.radarPanel.received ? "雷达详情" : "雷达 · 未收到"
    onClicked: root.radarPanel.open()
  }
}
