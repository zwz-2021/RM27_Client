import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Item {
  id: root
  required property ClientViewModel viewModel
  required property var field
  required property bool picking
  required property string xMetres
  required property string yMetres
  readonly property bool loadFailed: map.status === Image.Error
  signal pointSelected(string fieldX, string fieldY)

  objectName: "markField"
  Accessible.id: objectName
  Accessible.role: Accessible.Graphic
  Accessible.name: field.blue ? "蓝方标记地图" : "红方标记地图"
  visible: picking && map.status === Image.Ready
  Layout.preferredHeight: picking ? width * field.height / field.width : 0

  // P-004 点击坐标相对底图。Qt 已还原蓝方旋转，交给界面模型换算成米即可。
  function pickPoint(position)
  {
    const u = position.x / map.width
    const v = position.y / map.height
    const hit = viewModel.pickMapTarget(viewModel.draftContext, u, v)
    if (hit.x !== undefined && hit.y !== undefined) {
      pointSelected(hit.x, hit.y)
    }
  }

  Image {
    id: map
    anchors.fill: parent
    source: root.picking ? "qrc:/RM27/Client/images/mark-field.png" : ""
    rotation: root.field.blue ? 180 : 0
    fillMode: Image.Stretch
    smooth: true
    TapHandler {
      acceptedButtons: Qt.LeftButton
      onTapped: point => root.pickPoint(point.position)
    }
    Item {
      id: sentry
      readonly property var pose: root.viewModel.sentryMapMarker
      objectName: "sentryMapMarker"
      Accessible.id: objectName
      Accessible.role: Accessible.Graphic
      Accessible.name: root.viewModel.sentryPositionText
      visible: pose.u !== undefined
      x: (pose.u ?? 0) * map.width - width / 2
      y: (pose.v ?? 0) * map.height - height / 2
      width: 28
      height: 28
      // 仅编号抵消旋转，朝向标记随地图转动。
      rotation: -map.rotation
      Item {
        anchors.fill: parent
        visible: sentry.pose.yaw !== undefined
        rotation: (sentry.pose.yaw ?? 0) + map.rotation
        Rectangle {
          anchors.horizontalCenter: parent.horizontalCenter
          y: -7
          width: 8
          height: 14
          radius: 3
          color: "white"
          border.color: "#122942"
          border.width: 2
        }
      }
      Rectangle {
        anchors.fill: parent
        radius: width / 2
        border.color: "white"
        border.width: 2
        color: root.field.blue ? "#085db3" : "#b22a33"
        Text {
          anchors.centerIn: parent
          text: "7"
          color: "white"
          font.pixelSize: 16
          font.bold: true
        }
      }
    }
    Rectangle {
      readonly property var marker: root.viewModel.mapTargetMarker(root.xMetres, root.yMetres)
      visible: marker.u !== undefined
      x: (marker.u ?? 0) * map.width - width / 2
      y: (marker.v ?? 0) * map.height - height / 2
      width: 18
      height: 18
      radius: 9
      color: "#ffb935"
      border.width: 3
      border.color: "#152944"
      Rectangle {
        anchors.centerIn: parent
        width: 6
        height: 6
        radius: 3
        color: "#152944"
      }
    }
  }
}
