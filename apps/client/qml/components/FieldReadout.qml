import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property bool ready
  required property FieldRoute routeLayer
  required property FieldMarkers markerLayer
  readonly property var position: viewModel.fieldPosition
  Layout.fillWidth: true
  Layout.alignment: Qt.AlignTop
  Layout.minimumWidth: 0
  spacing: 10

  ReadingGroup {
    visible: root.ready && !!root.position.state
    heading: "本机位置"
    summaryId: "fieldPositionStatus"
    summary: root.position.state ?? ""
    summaryColor: root.position.detail || root.position.state === "已过期" ? Theme.amber : Theme.aqua
    GridLayout {
      Layout.fillWidth: true
      columns: 2
      uniformCellWidths: true
      columnSpacing: 8
      FieldValue { objectName: "fieldPositionX"; caption: "X"; reading: root.position.x ?? "" }
      FieldValue { objectName: "fieldPositionY"; caption: "Y"; reading: root.position.y ?? "" }
      FieldValue { objectName: "fieldPositionZ"; caption: "Z"; reading: root.position.z ?? "" }
      FieldValue { objectName: "fieldPositionYaw"; caption: "朝向"; reading: root.position.yaw ?? ""; unit: "°" }
    }
    TaskText {
      objectName: "fieldPositionDetail"
      text: root.position.detail ?? ""
      visible: !!text
      font.pixelSize: 14
      color: Theme.amber
    }
  }
  ReadingGroup {
    visible: root.ready && root.viewModel.commanderSeat
    heading: "己方哨兵位置"
    summary: String(root.viewModel.draftField.sentryId ?? "—")
    TaskText {
      text: root.viewModel.sentryPositionText || "等待哨兵位置同步"
    }
  }
  FieldPathReadout {
    reading: root.viewModel.fieldPath
    routeLayer: root.routeLayer
    visible: root.ready && !!reading.state
  }
  FieldTargetReadout {
    reading: root.viewModel.fieldMapClick
    markerLayer: root.markerLayer
    visible: root.ready && !!reading.state
  }
}
