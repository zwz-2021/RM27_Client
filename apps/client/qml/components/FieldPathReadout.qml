import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
  id: pathRow
  required property var reading
  required property bool compact
  required property real fullWidth
  required property FieldRoute routeLayer
  readonly property real statusWidth: pathStatus.Layout.preferredWidth

  implicitWidth: pathGrid.implicitWidth
  implicitHeight: pathGrid.implicitHeight

  GridLayout {
    id: pathGrid
    anchors.fill: parent
    // 收到详情时先等待布局扩展，避免文字挤入旧状态栏。
    visible: !pathRow.reading.detail
        || (width >= pathRow.fullWidth - parent.Layout.leftMargin - parent.Layout.rightMargin
            && height >= (narrow ? 2 * pathStatus.implicitHeight + rowSpacing : pathStatus.implicitHeight))
    columnSpacing: 12
    rowSpacing: 4
    // 列宽按最长读数预留，整包更新不应改变折行位置。
    readonly property bool narrow: pathRow.compact || width < pathStatus.Layout.preferredWidth
        + sender.Layout.preferredWidth + intention.Layout.preferredWidth
        + startX.Layout.preferredWidth + startY.Layout.preferredWidth
        + pathDetail.Layout.preferredWidth + columnSpacing * 5
    readonly property bool warning: pathRow.reading.state === "无法落图"
    columns: narrow ? 3 : 6
    Label {
      id: pathStatus
      objectName: "fieldPathStatus"
      Layout.preferredWidth: Math.max(implicitWidth, 128)
      Accessible.id: objectName
      Layout.row: 0
      Layout.column: 0
      text: pathRow.reading.state ? "最近路径 · " + pathRow.reading.state : ""
      leftPadding: pathRow.routeLayer.visible ? 14 : 0
      Rectangle {
        visible: pathRow.routeLayer.visible
        anchors.verticalCenter: parent.verticalCenter
        width: 10
        height: width
        radius: 5
        color: pathRow.routeLayer.ink
        border.color: pathRow.routeLayer.outline
      }
      font.pixelSize: 14
      font.bold: true
      color: pathGrid.warning ? "#914008" : pathRow.reading.state === "已收到" ? "#087354" : "#526078"
    }
    FieldValue {
      id: sender
      objectName: "fieldPathSender"
      Layout.preferredWidth: Math.max(implicitWidth, 150)
      Layout.row: 0
      Layout.column: 1
      visible: !!reading
      caption: "发送者 ID"
      reading: pathRow.reading.sender || ""
      unit: ""
    }
    FieldValue {
      id: intention
      objectName: "fieldPathIntention"
      Layout.preferredWidth: Math.max(implicitWidth, 174)
      Layout.row: 0
      Layout.column: 2
      visible: !!reading
      caption: "意图"
      reading: pathRow.reading.intention || ""
      unit: ""
    }
    FieldValue {
      id: startX
      objectName: "fieldPathX"
      Layout.preferredWidth: Math.max(implicitWidth, 151)
      Layout.row: pathGrid.narrow ? 1 : 0
      Layout.column: pathGrid.narrow ? 1 : 3
      visible: !!reading
      caption: "起点 X"
      reading: pathRow.reading.x || ""
    }
    FieldValue {
      id: startY
      objectName: "fieldPathY"
      Layout.preferredWidth: Math.max(implicitWidth, 151)
      Layout.row: pathGrid.narrow ? 1 : 0
      Layout.column: pathGrid.narrow ? 2 : 4
      visible: !!reading
      caption: "起点 Y"
      reading: pathRow.reading.y || ""
    }
    Label {
      id: pathDetail
      objectName: "fieldPathDetail"
      Layout.preferredWidth: Math.max(implicitWidth, 102)
      Accessible.id: objectName
      Layout.row: pathGrid.narrow ? 1 : 0
      Layout.column: pathGrid.narrow ? 0 : 5
      visible: text.length > 0
      text: pathRow.reading.detail || ""
      font.pixelSize: 13
      color: pathGrid.warning ? "#914008" : "#526078"
    }
  }
}
