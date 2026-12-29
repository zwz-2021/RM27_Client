import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property int fieldView: board.fieldView
  readonly property bool blue: board.blue
  readonly property bool ready: board.ready
  readonly property var positionData: viewModel.fieldPosition
  // 点选结果按原始米值留在本页。缩放时重新投影，切换视角时清空。
  property var picked: null
  onFieldViewChanged: picked = null
  spacing: 6

  Shortcut {
    sequence: "Esc"
    enabled: root.visible && !radar.visible && root.picked != null
    onActivated: root.picked = null
  }

  FieldRadar {
    id: radar
    rows: root.viewModel.fieldRadar
    receiver: root.ready ? (root.blue ? "蓝方" : "红方") + " · ID " + root.viewModel.configuredRobotId : ""
    connection: root.viewModel.connectionText
  }

  FieldToolbar {
    Layout.fillWidth: true
    viewModel: root.viewModel
    radarPanel: radar
    ready: root.ready
    blue: root.blue
  }

  Item {
    Layout.fillWidth: true
    Layout.fillHeight: true
    // 边界也可选。留出标记伸出地图的空间，不内移落点。
    Layout.topMargin: 14
    Layout.bottomMargin: 14

    FieldBoard {
      id: board
      viewModel: root.viewModel
      radarRows: radar.showMap ? radar.plottable : []
      picked: root.picked
      onPointSelected: metres => root.picked = metres
    }
  }

  FieldReadout {
    id: readout
    Layout.fillWidth: true
    ready: root.ready
    shortPage: root.height < 400
    dataRow: root.positionData
    pathData: root.viewModel.fieldPath
    clickData: root.viewModel.fieldMapClick
    routeLayer: board.routeLayer
    markerLayer: board.markerLayer
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 12
    Label {
      objectName: "fieldReadout"
      Accessible.id: objectName
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      color: board.markerLayer.pickVisible ? "#17243b" : "#526078"
      font.pixelSize: 14
      font.bold: board.markerLayer.pickVisible
      text: {
        if (!board.ready) {
          return ""
        }
        if (root.picked == null || !board.markerLayer.pickVisible) {
          return "点击底图查看场地坐标"
        }
        return "点选坐标   X " + root.picked.x.toFixed(3) + " 米   Y " + root.picked.y.toFixed(3) + " 米"
      }
      wrapMode: Text.Wrap
    }
    Label {
      visible: board.markerLayer.pickVisible && !radar.visible
      text: "Esc 清除"
      font.pixelSize: 13
      color: "#526078"
    }
    Label {
      text: "只读示意图 · 28 × 15 米"
      font.pixelSize: 12
      color: "#526078"
    }
  }
}
