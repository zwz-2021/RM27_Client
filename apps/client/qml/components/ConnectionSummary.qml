import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property var choice
  readonly property var network: choice.form || choice.defaults || ({})
  readonly property string registered: (choice.permissions || []).filter(row => row.configured)
                                      .map(row => row.title).join("、")
  spacing: 0

  component Detail: RowLayout {
    id: row
    required property string caption
    required property string value
    property bool numeric: false
    property string accessibleText: value
    property color valueColor: Theme.white
    Layout.fillWidth: true
    Layout.minimumHeight: 30
    spacing: 8
    Label {
      text: row.caption
      visible: text.length > 0
      color: Theme.muted
      font.pixelSize: 14
      Layout.alignment: Qt.AlignTop
      Layout.topMargin: 5
    }
    Label {
      Layout.fillWidth: true
      Layout.minimumWidth: 20
      Accessible.id: row.objectName
      Accessible.name: row.accessibleText
      text: row.value
      color: row.valueColor
      font.family: row.numeric ? Theme.numberFont : Theme.bodyFont
      font.pixelSize: row.numeric ? 16 : 14
      horizontalAlignment: row.caption ? Text.AlignRight : Text.AlignLeft
      wrapMode: Text.WrapAnywhere
      textFormat: Text.PlainText
    }
  }

  Detail {
    objectName: "selectionSummary"
    caption: root.choice.access ? "接入" : ""
    value: root.choice.access || "尚未选择连接对象"
    accessibleText: root.choice.summary || value
    valueColor: root.choice.access ? Theme.white : Theme.muted
  }
  Detail {
    objectName: "selectionPermissions"
    visible: root.choice.ready
    caption: "操作权限"
    value: root.choice.readOnly ? "只读辅助屏" : root.registered ? "已登记 · " + root.registered : "未登记 · 仅接收"
    valueColor: root.registered ? Theme.amber : Theme.white
  }
  Rectangle {
    Layout.fillWidth: true
    Layout.topMargin: 13
    Layout.bottomMargin: 13
    implicitHeight: 1
    color: Theme.rule
  }
  Detail {
    objectName: "selectionEndpoints"
    caption: root.choice.error ? "" : "MQTT 服务器"
    value: root.choice.error || (root.network.host + ":" + root.network.port)
    accessibleText: root.choice.error || root.choice.endpoints || value
    numeric: !root.choice.error
    valueColor: root.choice.error ? Theme.amber : Theme.white
  }
  Detail {
    visible: !root.choice.error
    caption: "UDP 本机监听"
    value: root.network.videoEnabled === false ? "图传关闭" : root.network.bindAddress + ":" + root.network.videoPort
    numeric: root.network.videoEnabled !== false
  }
}
