import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property int fieldView: viewModel.fieldView
  readonly property bool blue: fieldView === ClientViewModel.FieldBlue
  readonly property bool ready: blue || fieldView === ClientViewModel.FieldRed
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

    FieldSurface {
      id: surface
      objectName: "fieldSurface"
      Accessible.id: objectName
      Accessible.role: Accessible.Graphic
      Accessible.name: fieldImage.visible ? headingText : message.text
      readonly property string headingText: (root.blue ? "蓝方" : "红方") + "场地底图"
      readonly property rect field: root.ready ? root.viewModel.fieldRect(width, height) : Qt.rect(0, 0, 0, 0)

      function projectMetres(metres)
      {
        if (!fieldImage.visible || metres == null) {
          return null
        }
        return root.viewModel.fieldScreenPoint(width, height, metres)
      }

      Image {
        id: fieldImage
        objectName: "fieldImage"
        source: root.ready ? "qrc:/RM27/Client/images/field.png" : ""
        visible: root.ready && status === Image.Ready
        x: surface.field.x
        y: surface.field.y
        width: surface.field.width
        height: surface.field.height
        fillMode: Image.Stretch
        rotation: root.blue ? 180 : 0
        smooth: true
      }

      FieldRoute {
        id: route
        anchors.fill: parent
        visible: fieldImage.visible && root.viewModel.fieldPathPoints.length > 0
        viewModel: root.viewModel
        field: surface.field
      }

      RadarOverlay {
        anchors.fill: parent
        visible: fieldImage.visible && radar.showMap && rows.length > 0
        viewModel: root.viewModel
        rows: radar.plottable
        blueView: root.blue
        dpr: surface.dpr
        own: markers.ownPose.centre
        target: markers.targetPixel
        pick: markers.pickPixel
      }

      FieldMarkers {
        id: markers
        anchors.fill: parent
        dpr: surface.dpr
        robotId: root.viewModel.configuredRobotId
        // 即使尺寸和视角未变，也要在位置读数更新后重新投影。
        ownPose: fieldImage.visible && root.positionData.state !== undefined
                 ? root.viewModel.fieldMarker(surface.width, surface.height) : ({})
        targetPixel: surface.projectMetres(readout.clickData.point)
        pickPixel: surface.projectMetres(root.picked)
        glyphText: readout.clickData.glyph || ""
      }

      TapHandler {
        enabled: fieldImage.visible
        acceptedButtons: Qt.LeftButton
        onTapped: point => {
          root.picked = root.viewModel.fieldMetresAt(surface.width, surface.height, point.position)
        }
      }

      Label {
        id: message
        objectName: "fieldMessage"
        Accessible.id: objectName
        visible: !fieldImage.visible
        anchors.centerIn: parent
        width: Math.max(0, parent.width - 40)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        font.pixelSize: 16
        color: "#dbe5f1"
        text: {
          if (root.ready) {
            return fieldImage.status === Image.Error ? "底图加载失败" : "正在加载底图"
          }
          if (!root.viewModel.active) {
            return "数据源已停止，请在工作台启动"
          }
          if (root.viewModel.fieldView === ClientViewModel.FieldUnmatched) {
            return "收到的身份缺失或不匹配，等待本机身份"
          }
          if (root.viewModel.fieldView === ClientViewModel.FieldExpired) {
            return "本机身份已过期，等待重新同步"
          }
          return "等待本次连接的本机身份"
        }
      }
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
    routeLayer: route
    markerLayer: markers
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 12
    Label {
      objectName: "fieldReadout"
      Accessible.id: objectName
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      color: markers.pickVisible ? "#17243b" : "#526078"
      font.pixelSize: 14
      font.bold: markers.pickVisible
      text: {
        if (!fieldImage.visible) {
          return ""
        }
        if (root.picked == null || !markers.pickVisible) {
          return "点击底图查看场地坐标"
        }
        return "点选坐标   X " + root.picked.x.toFixed(3) + " 米   Y " + root.picked.y.toFixed(3) + " 米"
      }
      wrapMode: Text.Wrap
    }
    Label {
      visible: markers.pickVisible && !radar.visible
      text: "Esc 清除"
      font.pixelSize: 13
      color: "#526078"
    }
    Label {
      text: "只读底图 · 28 × 15 米"
      font.pixelSize: 12
      color: "#526078"
    }
  }
}
