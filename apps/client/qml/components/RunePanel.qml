import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  objectName: "runePanel"
  required property var reading
  padding: 16

  background: Rectangle {
    color: "#ffffff"
    radius: 8
    border.color: "#dde3ec"
  }

  GridLayout {
    anchors.fill: parent
    columns: root.availableWidth >= 1000 ? 4 : root.availableWidth >= 405 ? 2 : 1
    columnSpacing: 16
    rowSpacing: 14

    ColumnLayout {
      Layout.fillWidth: true
      Layout.preferredWidth: 170
      Layout.minimumWidth: 0
      Layout.alignment: Qt.AlignTop
      spacing: 4
      Label {
        Layout.fillWidth: true
        text: "本方能量机关"
        color: "#17243b"
        font.pixelSize: 17
        font.bold: true
        wrapMode: Text.Wrap
      }
      Label {
        objectName: "runeFreshness"
        Accessible.id: objectName
        text: root.reading.freshness ?? ""
        color: root.reading.stale ? "#9a4a07" : "#526078"
        font.pixelSize: 14
      }
    }
    ReadingValue {
      Layout.alignment: Qt.AlignTop
      Layout.preferredWidth: 220
      caption: "状态"
      key: "runeStatus"
      value: root.reading.status ?? ""
    }
    ReadingValue {
      Layout.alignment: Qt.AlignTop
      Layout.preferredWidth: 200
      caption: "已激活灯臂"
      key: "runeArms"
      value: root.reading.arms ?? ""
      ink: root.reading.invalidArms ? "#9a4a07" : "#17243b"
    }
    ReadingValue {
      Layout.alignment: Qt.AlignTop
      Layout.preferredWidth: 260
      caption: "平均环数"
      key: "runeAverage"
      value: root.reading.average ?? ""
      ink: root.reading.validScore ? "#006c56" : "#526078"
    }
  }
}
