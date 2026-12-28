import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  required property var rows
  required property bool showVideoHint

  padding: 20
  ColumnLayout {
    anchors.fill: parent
    spacing: 10
    Label {
      text: "逐消息接收状态"
      font.bold: true
    }
    Repeater {
      // 数量不变时复用控件。接收时刻只用于诊断，不重建整列。
      model: root.rows.length
      delegate: RowLayout {
        id: row
        required property int index
        readonly property var topicData: root.rows[index] ?? ({topic: "", state: ""})
        Layout.fillWidth: true
        ColumnLayout {
          Layout.fillWidth: true
          spacing: 3
          Label {
            Layout.fillWidth: true
            text: row.topicData.topic
            wrapMode: Text.WrapAnywhere
            color: "#526078"
          }
          Label {
            objectName: row.topicData.topic + "Detail"
            Accessible.id: objectName
            Layout.fillWidth: true
            text: row.topicData.detail || ""
            visible: text.length > 0
            wrapMode: Text.Wrap
            color: "#9a4c08"
          }
        }
        Label {
          objectName: row.topicData.topic + "Subscription"
          Accessible.id: objectName
          text: row.topicData.subscriptionText || ""
          color: ["denied", "failed"].includes(row.topicData.subscription) ? "#b45309" : "#526078"
        }
        Label {
          objectName: row.topicData.topic + "Status"
          Accessible.id: objectName
          text: row.topicData.state
          color: row.topicData.stale ? "#b45309" : (row.topicData.received ? "#067647" : "#748096")
        }
      }
    }
    Label {
      Layout.fillWidth: true
      visible: root.showVideoHint
      text: "图传 UDP 收包计数可在“运行信息”查看。"
      color: "#748096"
      wrapMode: Text.Wrap
    }
  }
}
