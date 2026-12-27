import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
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
      text: "接收资格和实际投递待核实。草稿不发送，收起或身份、局次变化时清空。"
      Layout.fillWidth: true
      color: "#526078"
      wrapMode: Text.Wrap
    }
  }
}
