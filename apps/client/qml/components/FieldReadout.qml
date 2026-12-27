import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
  id: readout
  required property var dataRow
  required property var pathData
  required property var clickData
  required property bool shortPage
  required property bool ready
  required property FieldRoute routeLayer
  required property FieldMarkers markerLayer

  readonly property bool compact: width < 850
  readonly property bool warning: dataRow.state === "已过期" || !!dataRow.detail
  visible: readout.ready && (!!dataRow.state || !!pathData.state || !!clickData.state)
  Layout.fillWidth: true
  readonly property int verticalInset: readout.shortPage ? 5 : 8
  implicitHeight: readings.implicitHeight + 2 * verticalInset
  radius: 6
  color: "#ffffff"
  border.color: "#dce3ec"

  GridLayout {
    id: readings
    // 只有状态且空间足够才并排，给地图多留高度。
    readonly property bool shareRow: !!readout.dataRow.state && !readout.dataRow.detail
        && !!readout.pathData.state && !readout.pathData.detail
        && width >= positionGrid.implicitWidth + path.statusWidth + 40
    readonly property bool shareMarker: shareRow && !!readout.clickData.state && !readout.clickData.target
        && width >= positionGrid.implicitWidth + path.statusWidth + marker.statusWidth + 68
    anchors.fill: parent
    anchors.margins: 8
    anchors.topMargin: readout.verticalInset
    anchors.bottomMargin: readout.verticalInset
    columns: shareMarker ? 3 : shareRow ? 2 : 1
    rowSpacing: readout.shortPage ? 3 : 5
    columnSpacing: 16

    GridLayout {
      id: positionGrid
      visible: !!readout.dataRow.state
      Layout.fillWidth: true
      Layout.leftMargin: 6
      Layout.rightMargin: 6
      columns: readout.compact ? 3 : 5
      columnSpacing: 16
      rowSpacing: 4
      Label {
        objectName: "fieldPositionStatus"
        Accessible.id: objectName
        Layout.rowSpan: readout.compact ? 2 : 1
        // 显示前先按真实文字预留宽度。
        text: readout.dataRow.state ? "本机位置 · " + readout.dataRow.state : ""
        font.pixelSize: 14
        font.bold: true
        color: readout.warning ? "#914008" : readout.dataRow.state === "已收到" ? "#087354" : "#526078"
      }
      FieldValue {
        objectName: "fieldPositionX"
        caption: "X"
        reading: readout.dataRow.x || ""
      }
      FieldValue {
        objectName: "fieldPositionY"
        caption: "Y"
        reading: readout.dataRow.y || ""
      }
      FieldValue {
        objectName: "fieldPositionZ"
        caption: "Z"
        reading: readout.dataRow.z || ""
      }
      FieldValue {
        objectName: "fieldPositionYaw"
        caption: "朝向"
        reading: readout.dataRow.yaw || ""
        unit: "°"
      }
    }
    Label {
      objectName: "fieldPositionDetail"
      Accessible.id: objectName
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      Layout.leftMargin: 6
      Layout.rightMargin: 6
      visible: text.length > 0
      text: readout.dataRow.detail || ""
      wrapMode: Text.Wrap
      font.pixelSize: 13
      color: "#914008"
    }

    Rectangle {
      visible: !readings.shareRow && !!readout.dataRow.state && !!readout.pathData.state
      Layout.fillWidth: true
      implicitHeight: 1
      color: "#e2e8f0"
    }

    FieldPathReadout {
      id: path
      visible: !!readout.pathData.state
      Layout.fillWidth: !readings.shareRow
      Layout.leftMargin: 6
      Layout.rightMargin: 6
      reading: readout.pathData
      compact: readout.compact
      fullWidth: readings.width
      routeLayer: readout.routeLayer
    }

    Rectangle {
      visible: !!readout.clickData.state && !readings.shareMarker
      Layout.columnSpan: readings.columns
      Layout.fillWidth: true
      implicitHeight: 1
      color: "#e2e8f0"
    }

    FieldTargetReadout {
      id: marker
      visible: !!readout.clickData.state
      Layout.columnSpan: readings.shareMarker ? 1 : readings.columns
      Layout.leftMargin: 6
      Layout.rightMargin: 6
      Layout.fillWidth: !readings.shareMarker
      Layout.minimumWidth: 0
      Layout.preferredWidth: readings.shareMarker ? statusWidth : 0
      reading: readout.clickData
      markerLayer: readout.markerLayer
    }
  }
}
