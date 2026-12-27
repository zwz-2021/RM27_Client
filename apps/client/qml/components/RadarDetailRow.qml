pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Rectangle {
  id: row
  property var entry: null
  property int number: -1
  property bool startsOwnTeam: false
  readonly property bool heading: number < 0
  height: heading ? 32 : 35
  color: heading ? "#e9eff7" : number % 2 ? "#f5f8fc" : "#ffffff"

  component Cell: Label {
    required property int rowIndex
    required property string column
    property Item previous: null
    required property real widthRatio
    // 在弹窗首帧确定每列位置，避免 Row 延迟布局时表头重叠。
    width: Math.floor(parent.width * widthRatio)
    x: previous ? previous.x + previous.width : 0
    objectName: "fieldRadar" + column + (rowIndex < 0 ? "Heading" : rowIndex)
    Accessible.id: objectName
    height: parent.height
    font.pixelSize: 14
    font.bold: rowIndex < 0
    color: rowIndex < 0 ? "#475569" : "#17243b"
    verticalAlignment: Text.AlignVCenter
    horizontalAlignment: Text.AlignHCenter
  }

  Rectangle {
    visible: row.startsOwnTeam
    height: 1
    width: parent.width
    color: "#cbd5e1"
  }

  // 最窄 640 像素窗口仍须同时容纳两轴米值和未知标识的十进制原值。
  Item {
    anchors.fill: parent
    Cell {
      id: teamCell
      rowIndex: row.number
      column: "Team"
      widthRatio: 0.13
      text: !row.entry ? "归属"
                       : (row.entry.enemy ? "敌方" : "我方") + (row.entry.blue ? " · 蓝" : " · 红")
      color: !row.entry ? "#475569" : row.entry.blue ? "#1d4ed8" : "#b4232c"
      font.bold: true
    }
    Cell {
      id: robotCell
      previous: teamCell
      rowIndex: row.number
      column: "Robot"
      widthRatio: 0.14
      text: row.entry ? row.entry.id + " " + row.entry.role : "编号与角色"
    }
    Cell {
      id: xCell
      previous: robotCell
      rowIndex: row.number
      column: "X"
      widthRatio: 0.17
      text: row.entry ? row.entry.x : "X（米）"
    }
    Cell {
      id: yCell
      previous: xCell
      rowIndex: row.number
      column: "Y"
      widthRatio: 0.17
      text: row.entry ? row.entry.y : "Y（米）"
    }
    Cell {
      id: locationCell
      previous: yCell
      rowIndex: row.number
      column: "Location"
      widthRatio: 0.15
      text: row.entry ? row.entry.location : "坐标"
    }
    Cell {
      previous: locationCell
      rowIndex: row.number
      column: "Highlight"
      widthRatio: 0.24
      text: row.entry ? row.entry.highlight : "特殊标识"
    }
  }
}
