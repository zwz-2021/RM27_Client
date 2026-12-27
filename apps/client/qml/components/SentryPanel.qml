import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  objectName: "sentryPanel"
  required property var reading
  property string effectText: ""
  padding: 16

  background: Rectangle {
    color: "#ffffff"
    radius: 8
    border.color: "#dde3ec"
  }

  GridLayout {
    id: grid
    anchors.fill: parent
    columns: root.availableWidth >= 500 ? 4 : root.availableWidth >= 340 ? 2 : 1
    columnSpacing: 16
    rowSpacing: 12

    ColumnLayout {
      Layout.fillWidth: true
      Layout.preferredWidth: 120
      spacing: 4

      Label {
        text: "哨兵姿态"
        color: "#17243b"
        font.pixelSize: 17
        font.bold: true
      }
      Label {
        objectName: "sentryFreshness"
        Accessible.id: objectName
        text: root.reading.freshness ?? ""
        color: root.reading.attention ? "#9a4a07" : "#526078"
        font.pixelSize: 14
      }
    }

    ReadingValue {
      Layout.preferredWidth: 196
      caption: "当前姿态"
      key: "sentryPosture"
      value: root.reading.posture ?? ""
    }
    ReadingValue {
      Layout.preferredWidth: 96
      caption: "弱化"
      key: "sentryWeakened"
      value: root.reading.weakened ?? ""
    }
    ReadingValue {
      Layout.preferredWidth: 96
      caption: "强化"
      key: "sentryPowered"
      value: root.reading.powered ?? ""
    }
    Label {
      Layout.fillWidth: true
      Layout.columnSpan: grid.columns
      objectName: "sentryEffect"
      Accessible.id: objectName
      Accessible.name: text
      visible: text.length > 0
      text: root.effectText
      wrapMode: Text.Wrap
      color: "#304d70"
    }
    Label {
      Layout.fillWidth: true
      Layout.columnSpan: grid.columns
      objectName: "sentrySelectionWindow"
      Accessible.id: objectName
      text: "哨兵控制方式选择 · " + (root.reading.selectionWindow ?? "时段未知")
      color: "#304d70"
      font.pixelSize: 14
      wrapMode: Text.Wrap
    }
  }
}
