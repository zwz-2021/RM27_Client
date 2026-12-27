import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
  required property bool wide

  visible: root.viewModel.selfCheckRows.length > 0
  padding: 20

  function statusColor(state)
  {
    switch (state) {
    case "error": return "#b42318"
    case "stale": return "#9a6700"
    case "ready": return "#17603a"
    default: return "#526078"
    }
  }

  ColumnLayout {
    anchors.fill: parent
    spacing: 12
    Label {
      objectName: "selfcheck_heading"
      text: (root.viewModel.commanderSeat ? "指挥" : root.viewModel.heavySeat ? "重装" : "步兵")
            + "本机接收自检"
      font.bold: true
      font.pixelSize: 18
    }
    Label {
      objectName: "selfCheckSummary"
      Layout.fillWidth: true
      text: root.viewModel.selfCheckSummary
      wrapMode: Text.Wrap
    }
    Label {
      Layout.fillWidth: true
      text: root.viewModel.commanderSeat
        ? "按空中系统编号核对身份、电源管理、图传和主控，时效 3 秒。接入编号不能证明设备上场或获得控制权限。"
        : root.viewModel.heavySeat
        ? "身份和模块状态按本机 3 秒时效更新。42 mm 测速、安装权限和实际安装结果分别核对。"
        : "自动随本会话更新。模块与身份采用本机 3 秒时效，视频采用 1 秒时效；这些是软件诊断门槛。"
      color: "#526078"
      wrapMode: Text.Wrap
    }
    GridLayout {
      Layout.fillWidth: true
      columns: root.wide ? 2 : 1
      columnSpacing: 24
      rowSpacing: 10
      Repeater {
        model: root.viewModel.selfCheckRows
        delegate: Label {
          required property var modelData
          objectName: "selfcheck_" + modelData.id
          Layout.fillWidth: true
          Layout.alignment: Qt.AlignTop
          text: modelData.text
          wrapMode: Text.Wrap
          color: root.statusColor(modelData.state)
        }
      }
    }
  }
}
