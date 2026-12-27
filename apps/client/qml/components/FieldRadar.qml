pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
  id: popup
  required property var rows
  required property string receiver
  required property string connection
  property bool showMap: false
  readonly property bool received: rows.length > 0
  // P-001 详情保留整包顺序。只有展示模型提供了场内坐标的行才能画点。
  readonly property var plottable: {
    const points = []
    for (const row of rows) {
      if (row.point != null) {
        points.push(row)
      }
    }
    return points
  }

  onReceivedChanged: {
    if (!received) {
      showMap = false
    }
  }

  function mapButtonText()
  {
    if (showMap) {
      return "隐藏落点"
    }
    return plottable.length > 0 ? "显示落点（" + plottable.length + "）" : "无可用落点"
  }

  parent: Overlay.overlay
  anchors.centerIn: parent
  width: Math.min(780, parent.width - 32)
  height: received ? 420 : 158
  padding: 16
  modal: true
  focus: true
  closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
  Overlay.modal: Rectangle { color: "#730b1629" }
  background: Rectangle {
    color: "#ffffff"
    radius: 10
    border.color: "#cbd5e1"
  }

  contentItem: Item {
    objectName: "fieldRadarPanel"
    Accessible.id: objectName
    Accessible.role: Accessible.Grouping
    Accessible.name: "雷达详情"

    RowLayout {
      anchors.left: parent.left
      anchors.right: parent.right
      height: 32
      spacing: 12
      Label {
        text: "雷达详情"
        font.pixelSize: 19
        font.bold: true
      }
      Label {
        objectName: "fieldRadarStatus"
        Accessible.id: objectName
        text: !popup.receiver ? "等待身份" : popup.received ? "最近实收" : "未收到"
        color: popup.received ? "#087354" : "#526078"
        font.pixelSize: 14
        font.bold: true
      }
      Label {
        objectName: "fieldRadarReceiver"
        Accessible.id: objectName
        Layout.fillWidth: true
        text: popup.receiver || popup.connection
        color: "#475569"
        font.pixelSize: 14
      }
      Button {
        objectName: "fieldRadarMapButton"
        Accessible.id: objectName
        visible: popup.received
        enabled: popup.showMap || popup.plottable.length > 0
        Layout.preferredWidth: 122
        Layout.preferredHeight: 32
        text: popup.mapButtonText()
        onClicked: {
          popup.showMap = !popup.showMap
          popup.close()
        }
      }
      Button {
        objectName: "fieldRadarClose"
        Accessible.id: objectName
        text: "关闭  Esc"
        Layout.preferredHeight: 32
        focus: true
        onClicked: popup.close()
      }
    }

    Label {
      anchors.centerIn: parent
      visible: !popup.received
      color: "#475569"
      font.pixelSize: 15
      text: popup.receiver ? "等待本次身份的第一包雷达数据" : "确认本机步兵身份后，才能区分敌我"
    }

    Item {
      y: 44
      width: parent.width
      height: parent.height - y
      visible: popup.received
      RadarDetailRow {
        id: headings
        width: parent.width
      }
      Repeater {
        // 整包替换时保留行控件，关闭详情后释放。
        model: popup.visible ? popup.rows.length : 0
        RadarDetailRow {
          required property int index
          // 直接给出纵坐标，弹窗重开首帧就能分开八行。
          y: headings.height + index * height
          width: parent.width
          number: index
          entry: popup.rows[index] || null
          startsOwnTeam: index > 0 && entry != null && !entry.enemy && popup.rows[index - 1]?.enemy === true
        }
      }
    }
    Label {
      objectName: "fieldRadarNote"
      Accessible.id: objectName
      visible: popup.received
      anchors.bottom: parent.bottom
      anchors.left: parent.left
      color: "#475569"
      font.pixelSize: 13
      text: "只显示最近一包。坐标和特殊标识不能证明当前位置或增益。"
    }
  }
}
