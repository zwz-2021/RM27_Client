import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
  id: markerRow
  required property var reading
  required property FieldMarkers markerLayer
  readonly property real statusWidth: markerStatus.implicitWidth

  implicitHeight: markerTarget.text ? markerTarget.y + markerTarget.implicitHeight : markerStatus.implicitHeight

  // 同一帧按新包的文字宽度折行，避免长编号短暂占用旧坐标。
  component MarkerLabel: Label {
    property bool warning: false
    property Item previous: null
    readonly property real nextX: previous ? previous.x + previous.implicitWidth + 12 : 0
    readonly property bool wrapped: previous !== null && nextX + implicitWidth > parent.width
    x: wrapped ? 0 : nextX
    y: previous ? previous.y + (wrapped ? previous.implicitHeight + 5 : 0) : 0
    Accessible.id: objectName
    visible: text.length > 0 && parent.height >= parent.implicitHeight
    textFormat: Text.PlainText
    font.pixelSize: 14
    color: warning ? "#914008" : "#17243b"
  }

  MarkerLabel {
    id: markerStatus
    objectName: "fieldMapClickStatus"
    text: markerRow.reading.state ? "最近标记 · " + markerRow.reading.state : ""
    // 目标图标留固定宽度，切换编号目标时后续文字不跳动。
    rightPadding: 15
    Rectangle {
      visible: markerRow.markerLayer.targetVisible
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      width: 11
      height: width
      color: "transparent"
      border.width: 2
      border.color: markerRow.markerLayer.targetInk
    }
    font.bold: true
    color: markerRow.reading.state === "已收到" ? "#087354" : "#526078"
  }
  MarkerLabel {
    id: markerScope
    objectName: "fieldMapClickScope"
    previous: markerStatus
    text: markerRow.reading.scope || ""
  }
  MarkerLabel {
    id: markerKind
    objectName: "fieldMapClickKind"
    previous: markerScope
    text: markerRow.reading.kind || ""
  }
  MarkerLabel {
    id: markerIcon
    objectName: "fieldMapClickIcon"
    previous: markerKind
    text: markerRow.reading.icon || ""
    warning: !!markerRow.reading.badIcon
  }
  MarkerLabel {
    id: markerRecipients
    objectName: "fieldMapClickRecipients"
    previous: markerIcon.text ? markerIcon : markerKind
    text: markerRow.reading.recipients || ""
    warning: !!markerRow.reading.badPadding
  }
  MarkerLabel {
    id: markerTarget
    objectName: "fieldMapClickTarget"
    previous: markerRecipients
    text: markerRow.reading.target || ""
    warning: !!markerRow.reading.badPoint
  }
}
