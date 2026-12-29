import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  objectName: "sentryResultPanel"
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.sentryResultReading
  readonly property var rows: reading.items ?? []
  readonly property var requests: viewModel.sentryCommands.filter(row =>
                                  viewModel.sentryCommandStates[String(row.id)]?.requestId)
  property bool local: false
  signal back()
  spacing: 10

  TaskValue {
    caption: "哨兵干预结果"
    value: root.reading.freshness || "等待同步"
    ink: root.reading.attention ? Theme.amber : Theme.muted
  }
  RowLayout {
    spacing: 8
    Layout.fillWidth: true
    GlassButton {
      objectName: "sentryResultCount"
      Layout.fillWidth: true
      selected: !root.local
      text: "实收 " + (root.reading.count ?? "0") + " 份"
      onClicked: root.local = false
    }
    GlassButton {
      objectName: "localSentryOrders"
      Layout.fillWidth: true
      selected: root.local
      text: "本机 " + root.requests.length + " 项"
      onClicked: root.local = true
    }
  }

  // 报文没有发起方。同号实收不能归到某一笔本机操作。
  ColumnLayout {
    visible: !root.local
    Layout.fillWidth: true
    spacing: 9
    TaskText {
      objectName: "sentryResultNote"
      text: "最新在上，最多 5 份。报文未标明发起方。"
      color: Theme.muted
      font.pixelSize: 14
    }
    RowLayout {
      Layout.fillWidth: true
      visible: root.rows.length > 0
      TaskText { text: "指令号与操作"; color: Theme.muted; font.pixelSize: 14 }
      TaskText { text: "结果码与含义"; color: Theme.muted; font.pixelSize: 14; horizontalAlignment: Text.AlignRight }
    }
    TaskText {
      visible: !root.rows.length
      text: "暂无干预结果"
      color: Theme.muted
    }
    Repeater {
      model: root.rows
      delegate: ColumnLayout {
        id: row
        required property int index
        required property var modelData
        Layout.fillWidth: true
        spacing: 8
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
        RowLayout {
          Layout.fillWidth: true
          spacing: 10
          TaskText {
            objectName: "sentryResultCommand" + row.index
            Layout.preferredWidth: 14
            text: row.modelData.command
            font.bold: row.index === 0
          }
          TaskText {
            objectName: "sentryResultCode" + row.index
            Layout.preferredWidth: 10
            horizontalAlignment: Text.AlignRight
            text: row.modelData.result
            font.bold: row.index === 0
            color: row.modelData.outcome === "success" ? Theme.aqua
                 : row.modelData.outcome === "failure" ? Theme.amber : Theme.muted
          }
        }
      }
    }
  }

  ColumnLayout {
    Layout.fillWidth: true
    visible: root.local
    spacing: 10
    TaskText {
      text: root.requests.length ? "按指令号列出本机最近一笔申请。" : "本局暂无本机干预申请。"
      color: Theme.muted
    }
    Repeater {
      model: root.requests
      delegate: ColumnLayout {
        id: record
        required property var modelData
        Layout.fillWidth: true
        spacing: 9
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
        CommandReceipt {
          command: root.viewModel.sentryCommandStates[String(record.modelData.id)]
          actionText: record.modelData.label
        }
      }
    }
  }
  GlassButton {
    objectName: "backFromSentryResults"
    Layout.fillWidth: true
    text: "返回哨兵"
    onClicked: root.back()
  }
}
