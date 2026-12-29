import QtQuick
import QtQuick.Layouts

GridLayout {
  id: root
  required property var labels
  required property string prefix
  property int currentIndex: 0
  Layout.fillWidth: true
  columns: width >= labels.length * 136 ? labels.length : 2
  uniformCellWidths: true
  columnSpacing: 10
  rowSpacing: 8

  Repeater {
    model: root.labels
    delegate: GlassButton {
      required property int index
      required property string modelData
      Layout.fillWidth: true
      objectName: root.prefix + index
      text: modelData
      selected: root.currentIndex === index
      onClicked: root.currentIndex = index
    }
  }
}
