pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  objectName: "sentryResultPanel"
  required property var reading
  readonly property var rows: reading.items ?? []
  readonly property bool wide: rows.length > 0 && availableWidth >= 780
  padding: 16

  background: Rectangle {
    color: "#ffffff"
    radius: 8
    border.color: "#dde3ec"
  }

  GridLayout {
    anchors.fill: parent
    columns: root.wide ? 2 : 1
    columnSpacing: 32
    rowSpacing: 8

    ColumnLayout {
      Layout.alignment: Qt.AlignTop
      Layout.fillWidth: true
      Layout.preferredWidth: 320
      spacing: 6

      RowLayout {
        Layout.fillWidth: true
        spacing: 12

        Label {
          text: "哨兵干预结果"
          color: "#17243b"
          font.pixelSize: 17
          font.bold: true
        }
        Label {
          objectName: "sentryResultFreshness"
          Accessible.id: objectName
          text: root.reading.freshness ?? ""
          color: root.reading.attention ? "#9a4a07" : "#526078"
          font.pixelSize: 14
        }
        Label {
          objectName: "sentryResultCount"
          Accessible.id: objectName
          Layout.fillWidth: true
          horizontalAlignment: root.wide ? Text.AlignLeft : Text.AlignRight
          text: "共 " + (root.reading.count ?? "0") + " 份"
          color: "#334765"
          font.pixelSize: 14
        }
      }

      Label {
        objectName: "sentryResultNote"
        Accessible.id: objectName
        text: "最新在上，最多 5 份。回执未标明发起方。"
        color: "#526078"
        font.pixelSize: 14
      }
    }

    ColumnLayout {
      id: table
      readonly property real commandWidth: Math.min(300, root.availableWidth * (root.wide ? 0.27 : 0.54))
      Layout.fillWidth: true
      Layout.preferredWidth: 460
      visible: root.rows.length > 0
      spacing: 6

      RowLayout {
        Layout.fillWidth: true
        spacing: 12

        Label {
          Layout.preferredWidth: table.commandWidth
          text: "指令号与操作"
          color: "#526078"
          font.pixelSize: 13
        }
        Label {
          Layout.fillWidth: true
          text: "结果码与含义"
          color: "#526078"
          font.pixelSize: 13
        }
      }

      Rectangle {
        Layout.fillWidth: true
        implicitHeight: 1
        color: "#dde3ec"
      }

      Repeater {
        model: root.rows.length
        delegate: RowLayout {
          id: row
          required property int index
          readonly property var report: root.rows[index]
          Layout.fillWidth: true
          spacing: 12

          Label {
            objectName: "sentryResultCommand" + row.index
            Accessible.id: objectName
            Layout.preferredWidth: table.commandWidth
            text: row.report?.command ?? ""
            color: "#17243b"
            font.pixelSize: 15
            font.bold: row.index === 0
          }
          Label {
            objectName: "sentryResultCode" + row.index
            Accessible.id: objectName
            Layout.fillWidth: true
            text: row.report?.result ?? ""
            color: row.report?.outcome === "success" ? "#067647"
                 : row.report?.outcome === "failure" ? "#a33622" : "#526078"
            font.pixelSize: 15
            font.bold: row.index === 0
          }
        }
      }
    }
  }
}
