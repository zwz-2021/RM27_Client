import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

// 固定标题，只有内容区可滚动。随当前任务销毁，未提交的表单不跨任务保留。
Rectangle {
  id: root
  required property string title
  required property real maxHeight
  property color accent: Theme.aqua
  default property alias body: column.data
  signal dismissed()
  readonly property int padding: width >= 320 ? 18 : 12
  implicitHeight: Math.min(maxHeight, column.implicitHeight + 70 + padding)
  color: "#f51a1e21"
  border.color: Theme.rule
  radius: 3

  Rectangle { width: parent.width; height: 2; color: root.accent }
  RowLayout {
    x: root.padding
    width: parent.width - 2 * x
    y: 12
    height: 32
    TaskText {
      text: root.title
      font.bold: true
      font.pixelSize: 20
    }
    GlassButton {
      objectName: "dismissTask"
      text: "收起  Esc"
      font.pixelSize: 14
      Layout.preferredHeight: 30
      Layout.preferredWidth: 90
      onClicked: root.dismissed()
    }
  }
  Rectangle {
    y: 54
    x: root.padding
    width: parent.width - 2 * x
    height: 1
    color: Theme.rule
  }
  FocusScroll {
    y: 66
    x: root.padding
    width: parent.width - 2 * x + 10
    height: Math.max(0, root.height - y - root.padding)
    contentHeight: column.implicitHeight
    ColumnLayout {
      id: column
      width: parent.width - 10
      spacing: 10
    }
  }
}
