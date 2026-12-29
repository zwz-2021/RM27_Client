import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"
import "../components/Theme.js" as Theme

GridLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property bool escapeBusy: radar.visible || picked !== null
  readonly property int fieldView: board.fieldView
  property var picked: null
  Layout.fillWidth: true
  columns: width >= 875 ? 2 : 1
  columnSpacing: 18
  rowSpacing: 12

  // 本地读数只属于本页。缩放重新投影，换局、切换视角或关闭时丢弃。
  onFieldViewChanged: picked = null
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.picked = null }
  }
  Shortcut {
    sequence: "Esc"
    autoRepeat: false
    enabled: root.visible && !radar.visible && root.picked !== null
    onActivated: root.picked = null
  }
  FieldRadar {
    id: radar
    rows: root.viewModel.fieldRadar
    receiver: board.ready ? (board.blue ? "蓝方" : "红方") + " · ID " + root.viewModel.configuredRobotId : ""
    connection: root.viewModel.connectionText
  }

  ColumnLayout {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Layout.preferredWidth: 605
    Layout.alignment: Qt.AlignTop
    spacing: 8
    FieldToolbar {
      viewModel: root.viewModel
      radarPanel: radar
      ready: board.ready
      blue: board.blue
    }

    Item {
      Layout.fillWidth: true
      Layout.margins: 14
      implicitHeight: Math.round(width * 15 / 28)
      FieldBoard {
        id: board
        objectName: "detailFieldSurface"
        viewModel: root.viewModel
        radarRows: radar.showMap ? radar.plottable : []
        picked: root.picked
        onPointSelected: metres => root.picked = metres
      }
    }
    RowLayout {
      Layout.fillWidth: true
      TaskText {
        objectName: "fieldReadout"
        text: !board.ready ? "等待本机身份" : !root.picked ? "点击地图查看坐标，仅在本机显示"
              : "本地点选　X " + root.picked.x.toFixed(3) + " m　Y " + root.picked.y.toFixed(3) + " m"
        color: root.picked ? Theme.white : Theme.muted
        font.bold: !!root.picked
      }
      GlassButton {
        objectName: "clearFieldPoint"
        text: "Esc　清除"
        implicitWidth: 112
        enabled: root.picked !== null
        onClicked: root.picked = null
      }
    }
    TaskText {
      text: "场地示意图　28 × 15 m　·　朝向与地标待现场标定"
      font.pixelSize: 14
      color: Theme.muted
    }
  }

  FieldReadout {
    Layout.preferredWidth: 395
    viewModel: root.viewModel
    ready: board.ready
    routeLayer: board.routeLayer
    markerLayer: board.markerLayer
  }
}
