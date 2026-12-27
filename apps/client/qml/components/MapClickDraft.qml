import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
  readonly property var field: viewModel.draftField
  readonly property bool picking: target.currentIndex === 0 && field.blue !== undefined
  padding: 16
  background: Rectangle { color: "#ffffff"; border.color: "#dde3ec"; radius: 8 }

  ColumnLayout {
    anchors.fill: parent
    spacing: 8
    Label {
      text: "指挥标记草稿 · 仅核对格式和阵营"
      font.bold: true
      font.pixelSize: 16
      color: "#153f6b"
    }
    GridLayout {
      Layout.fillWidth: true
      columns: root.availableWidth >= 740 ? 4 : 2
      columnSpacing: 10
      rowSpacing: 6
      Label { text: "接收范围" }
      ComboBox {
        id: scope
        Accessible.name: "接收范围"
        Layout.fillWidth: true
        model: ["指定编号", "广播（不含哨兵）", "广播（含哨兵）"]
      }
      Label { text: "己方编号" }
      TextField {
        id: recipients
        objectName: "markRecipients"
        Accessible.id: objectName
        Accessible.name: "己方接收编号"
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        enabled: scope.currentIndex === 0
        placeholderText: enabled ? (root.viewModel.configuredRobotId === 6 ? "例如 1,7" : "例如 101,107") : "广播无需指定"
      }
      Label { text: "标记类型" }
      ComboBox {
        id: style
        Accessible.name: "标记类型"
        Layout.fillWidth: true
        model: ["攻击", "防御", "警戒", "自定义"]
      }
      Label { text: "自定义图标" }
      TextField {
        id: iconCode
        Accessible.name: "自定义图标"
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        enabled: style.currentIndex === 3
        placeholderText: enabled ? "C–L、N、O、Q–Z" : ""
      }
      Label { text: "目标" }
      ComboBox {
        id: target
        Accessible.name: "标记目标"
        Layout.fillWidth: true
        model: ["地图坐标", "对方机器人"]
      }
      Label { text: target.currentIndex === 0 ? "场地坐标（米）" : "对方编号" }
      RowLayout {
        Layout.fillWidth: true
        TextField {
          id: xInput
          objectName: "markX"
          Accessible.id: objectName
          Accessible.name: "场地 X 米"
          Layout.fillWidth: true
          Layout.minimumWidth: 0
          visible: target.currentIndex === 0
          placeholderText: "X  0–28"
        }
        TextField {
          id: yInput
          objectName: "markY"
          Accessible.id: objectName
          Accessible.name: "场地 Y 米"
          Layout.fillWidth: true
          Layout.minimumWidth: 0
          visible: target.currentIndex === 0
          placeholderText: "Y  0–15"
        }
        TextField {
          id: opponent
          Accessible.name: "对方编号"
          Layout.fillWidth: true
          Layout.minimumWidth: 0
          visible: target.currentIndex === 1
          placeholderText: "对方机器人 ID"
        }
      }
    }
    Label {
      objectName: "markDraftResult"
      Accessible.id: objectName
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      textFormat: Text.PlainText
      text: root.viewModel.checkMapDraft(root.viewModel.draftContext, scope.currentIndex, recipients.text,
                                         style.currentIndex + 1, iconCode.text, target.currentIndex + 1,
                                         xInput.text, yInput.text, opponent.text)
      font.bold: true
      color: "#153f6b"
      wrapMode: Text.Wrap
    }
    Label {
      visible: root.picking
      text: map.status === Image.Error ? "地图无法加载，请手填坐标。"
            : (root.field.blue ? "蓝方视角 · 原点在右上" : "红方视角 · 原点在左下")
              + " · 点选地图填写坐标。7 为己方哨兵，黄点为本地目标。"
      Layout.fillWidth: true
      color: "#304d70"
      wrapMode: Text.Wrap
    }
    Item {
      objectName: "markField"
      Accessible.id: objectName
      Accessible.role: Accessible.Graphic
      Accessible.name: root.field.blue ? "蓝方标记地图" : "红方标记地图"
      visible: root.picking && map.status === Image.Ready
      Layout.alignment: Qt.AlignHCenter
      Layout.preferredWidth: Math.min(root.availableWidth, 840)
      Layout.preferredHeight: root.picking ? width * root.field.height / root.field.width : 0
      Image {
        id: map
        anchors.fill: parent
        source: root.picking ? "qrc:/RM27/Client/images/mark-field.png" : ""
        rotation: root.field.blue ? 180 : 0
        fillMode: Image.Stretch
        smooth: true
        TapHandler {
          acceptedButtons: Qt.LeftButton
          onTapped: point => {
            const hit = root.viewModel.pickMapTarget(root.viewModel.draftContext,
                                                     point.position.x / map.width,
                                                     point.position.y / map.height)
            if (hit.x === undefined) return
            xInput.text = hit.x
            yInput.text = hit.y
          }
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
          // Keep the number upright. The nose follows the map's half turn.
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
          readonly property var marker: root.viewModel.mapTargetMarker(xInput.text, yInput.text)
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
    Label {
      text: "接收资格和实际投递待核实。草稿不发送，收起或身份、局次变化时清空。"
      Layout.fillWidth: true
      color: "#526078"
      wrapMode: Text.Wrap
    }
  }
}
