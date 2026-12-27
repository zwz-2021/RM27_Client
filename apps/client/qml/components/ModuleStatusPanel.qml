import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  required property string status
  required property var rows
  required property string summary

  function moduleColor(state)
  {
    switch (state) {
    case "online":
    case "permission_granted":
      return "#067647"
    case "offline":
    case "installation_invalid":
      return "#b42318"
    case "stale":
      return "#b45309"
    default:
      return "#526078"
    }
  }

  padding: 20
  ColumnLayout {
    anchors.fill: parent
    spacing: 10
    Label {
      objectName: "moduleStatus"
      Accessible.id: objectName
      text: "机器人模块 · " + root.status
      font.bold: true
    }
    GridLayout {
      Layout.fillWidth: true
      columns: root.width >= 900 ? 2 : 1
      columnSpacing: 24
      rowSpacing: 10
      Repeater {
        model: root.rows
        delegate: Label {
          required property var modelData
          Layout.fillWidth: true
          Layout.preferredWidth: 1
          objectName: "module_" + modelData.field
          Accessible.id: objectName
          text: modelData.label + "：" + modelData.text
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
          color: root.moduleColor(modelData.state)
        }
      }
    }
    Label {
      objectName: "moduleSummary"
      Accessible.id: objectName
      Layout.fillWidth: true
      text: root.summary
      color: "#748096"
      wrapMode: Text.Wrap
    }
  }
}
