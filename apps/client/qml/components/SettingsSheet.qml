import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

// 设置明细只在打开时加载。标题和返回固定，长读数跟随内容滚动。
Rectangle {
  id: root
  required property string title
  property string subtitle: ""
  property bool escapeEnabled: true
  readonly property real zoom: Math.min(1.6, Math.max(1, Math.min(width / 1280, height / 680)))
  readonly property alias viewport: scroll
  default property alias body: fields.data
  signal dismissed()
  Accessible.role: Accessible.Dialog
  Accessible.name: title
  color: "#80090d12"

  Shortcut {
    sequence: "Esc"
    autoRepeat: false
    enabled: root.visible && root.enabled && root.escapeEnabled
    onActivated: root.dismissed()
  }
  GlassPanel {
    id: panel
    anchors.centerIn: parent
    scale: root.zoom
    width: Math.min(1068, root.width / scale - 36)
    height: Math.min(root.height / scale - 26, scroll.contentHeight + scroll.y + 16)

    RowLayout {
      id: header
      x: 24
      y: 17
      width: parent.width - 48
      spacing: 18
      TaskText {
        Layout.fillWidth: false
        text: root.title
        font.pixelSize: 23
        font.bold: true
      }
      TaskText {
        text: root.subtitle
        color: Theme.muted
      }
      GlassButton {
        objectName: "closeSettingsSheet"
        text: "返回　Esc"
        implicitWidth: 122
        onClicked: root.dismissed()
      }
    }
    Rectangle {
      x: header.x
      width: header.width
      y: header.y + header.height + 14
      height: 1
      color: Theme.rule
    }
    FocusScroll {
      id: scroll
      x: 24
      y: header.y + header.height + 19
      width: parent.width - 38
      height: parent.height - y - 16
      contentHeight: fields.implicitHeight + 16
      ColumnLayout {
        id: fields
        width: parent.width - 10
        y: 8
        spacing: 12
      }
    }
  }
}
