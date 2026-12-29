import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property QtObject indicators
  readonly property var ordered: {
    // 只把有明确失败回执的行提前。等待确认、未收报文和过期各自保留原义。
    const failures = []
    const others = []
    for (const topic of indicators.topics) {
      if (topic.subscription === "denied" || topic.subscription === "failed")
        failures.push(topic)
      else
        others.push(topic)
    }
    return { rows: failures.concat(others), failures: failures.length }
  }
  Layout.fillWidth: true
  spacing: 12

  TaskText {
    objectName: "subscriptionSummary"
    text: "MQTT " + root.indicators.brokerText + "　·　获准 " + root.indicators.subscriptionText
          + (root.ordered.failures ? "　·　被拒或失败 " + root.ordered.failures + " 项，已排在最前" : "")
          + "　·　订阅回执与实收状态分列"
    color: root.ordered.failures ? Theme.amber : Theme.muted
  }
  GridLayout {
    Layout.fillWidth: true
    columns: root.width >= 974 ? 2 : 1
    uniformCellWidths: true
    columnSpacing: 14
    rowSpacing: 3
    Repeater {
      // 数量不变时复用控件，不因时效变化重建。
      model: root.ordered.rows.length
      delegate: Rectangle {
        id: row
        required property int index
        readonly property var sample: root.ordered.rows[index] ?? ({})
        readonly property bool failed: index < root.ordered.failures
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredWidth: 1
        implicitHeight: Math.max(37, values.implicitHeight + 12)
        color: failed ? "#4da06817" : "#39050b10"
        ColumnLayout {
          id: values
          x: 11
          width: parent.width - 22
          anchors.verticalCenter: parent.verticalCenter
          spacing: 4
          RowLayout {
            Layout.fillWidth: true
            spacing: 10
            TaskText {
              text: row.sample.topic ?? ""
              font.pixelSize: 14
              font.bold: row.failed
              wrapMode: Text.WrapAnywhere
              color: row.failed ? Theme.amber : Theme.white
            }
            TaskText {
              objectName: row.sample.topic + "Subscription"
              Layout.fillWidth: false
              Layout.preferredWidth: 112
              font.pixelSize: 14
              text: row.sample.subscriptionText ?? "等待确认"
              color: row.failed ? Theme.amber : Theme.muted
            }
            TaskText {
              objectName: row.sample.topic + "Status"
              Layout.fillWidth: false
              Layout.preferredWidth: 52
              horizontalAlignment: Text.AlignRight
              text: row.sample.state ?? "未收到"
              color: row.sample.stale ? Theme.amber : row.sample.received ? Theme.aqua : Theme.muted
            }
          }
          TaskText {
            objectName: row.sample.topic + "Detail"
            visible: !!text
            text: row.sample.detail ?? ""
            color: Theme.amber
            font.pixelSize: 14
          }
        }
      }
    }
  }
}
