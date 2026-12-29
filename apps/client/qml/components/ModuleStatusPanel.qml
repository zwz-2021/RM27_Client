import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property var moduleCheck
  Layout.fillWidth: true
  spacing: 10

  TaskText {
    objectName: "moduleStatus"
    text: root.viewModel.moduleStatusText + "　·　" + (root.moduleCheck?.reason ?? "等待同步")
    color: root.moduleCheck?.state === "ready" ? Theme.white : Theme.amber
  }
  GridLayout {
    Layout.fillWidth: true
    columns: root.width >= 890 ? 2 : 1
    uniformCellWidths: true
    columnSpacing: 16
    rowSpacing: 3
    Repeater {
      model: root.viewModel.moduleRows
      delegate: Rectangle {
        id: row
        required property var modelData
        readonly property var check: root.viewModel.selfCheckRows.find(item => item.id === "module_" + modelData.field)
        readonly property bool failed: check?.state === "error" || check?.state === "stale"
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        Layout.fillHeight: true
        implicitHeight: Math.max(44, detail.implicitHeight + 12)
        color: failed ? "#42a06817" : "#39050b10"
        RowLayout {
          id: detail
          x: 13
          width: parent.width - 26
          anchors.verticalCenter: parent.verticalCenter
          spacing: 10
          TaskText {
            objectName: "selfcheck_module_" + row.modelData.field
            text: row.modelData.label
            Accessible.name: row.check?.text ?? text
            Layout.fillWidth: false
            font.bold: true
          }
          TaskText {
            objectName: "module_" + row.modelData.field
            // 不适用项保留报文原值。安装权限只说明是否获准，不能作在线结论。
            text: row.modelData.text
            Accessible.name: row.modelData.label + " · " + text
            color: row.failed ? Theme.amber : row.check?.state === "ready" ? Theme.aqua
                   : row.check?.state === "reported" ? Theme.white : Theme.muted
            horizontalAlignment: Text.AlignRight
          }
        }
        HoverHandler { id: hover }
        ToolTip.visible: hover.hovered
        ToolTip.text: row.check?.text ?? ""
      }
    }
  }
  TaskText {
    objectName: "moduleSummary"
    text: root.viewModel.moduleSummary
    color: Theme.muted
    font.pixelSize: 14
  }
}
