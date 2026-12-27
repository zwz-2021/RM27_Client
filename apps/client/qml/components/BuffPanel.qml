import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  required property var rows
  signal returnRequested()
  readonly property bool compact: availableWidth < 900
  padding: 16

  background: Rectangle {
    color: "#ffffff"
    radius: 8
    border.color: "#dde3ec"
  }

  // 上方内容换行时，仅在用户仍停留于跳转位置的情况下跟随。
  property Flickable viewport: null
  property real jumpY: -1

  function showReadings()
  {
    if (viewport) {
      jumpY = y
      viewport.contentY = y
    }
  }

  onYChanged: {
    if (viewport && jumpY >= 0 && !viewport.moving && Math.abs(viewport.contentY - jumpY) < 1) {
      showReadings()
    }
  }

  onReturnRequested: {
    jumpY = -1
    if (viewport) {
      viewport.contentY = 0
    }
  }

  ColumnLayout {
    anchors.fill: parent
    spacing: 10
    RowLayout {
      Layout.fillWidth: true
      spacing: 12
      Label {
        objectName: "buffHeading"
        Accessible.id: objectName
        text: "本机增益"
        font.pixelSize: 17
        font.bold: true
        color: "#17243b"
      }
      Label {
        objectName: "buffHint"
        Accessible.id: objectName
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        textFormat: Text.PlainText
        font.pixelSize: 14
        wrapMode: Text.Wrap
        color: "#526078"
        text: root.rows.length ? "按类型保留最近读数，估算时间仅供参考" : "未收到本机增益"
      }
      ToolButton {
        objectName: "buffReturnButton"
        Accessible.id: objectName
        text: "返回顶部"
        onClicked: root.returnRequested()
      }
    }

    Repeater {
      model: root.rows
      delegate: BuffRow {
        compact: root.compact
      }
    }
  }
}
