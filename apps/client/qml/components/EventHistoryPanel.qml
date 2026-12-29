import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

GridLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property bool ready: viewModel.sessionReading.identityReady === true
  readonly property var events: ready ? viewModel.eventReading : ({})
  readonly property var penalty: ready ? viewModel.penaltyReading : ({})
  property bool byKind: false

  // 最近五条来自实收队列。同类同参也可能是两次独立通知。
  readonly property var rows: {
    if (!byKind)
      return events.history ?? []
    const latest = events.byId ?? {}
    return Object.keys(latest).map(key => latest[key]).sort((a, b) => b.sequence - a.sequence)
  }

  columns: width >= 805 ? 2 : 1
  columnSpacing: 14
  rowSpacing: 14

  ReadingGroup {
    Layout.preferredWidth: 5
    heading: "本局通知"
    summary: root.ready ? "已收 " + (root.events.count ?? 0) + " 条" : "等待身份"

    RowLayout {
      Layout.fillWidth: true
      TaskText {
        text: root.byKind ? "各类最后一次　·　新到旧" : "最近五条　·　旧到新"
        color: Theme.muted
      }
      GlassButton {
        objectName: "toggleEventKinds"
        text: root.byKind ? "看最近五条" : "按类别查看"
        implicitWidth: 120
        onClicked: root.byKind = !root.byKind
      }
    }
    TaskText {
      visible: root.rows.length === 0
      text: root.ready ? "本局尚未收到有效通知" : "等待本机身份确认"
      color: Theme.muted
    }
    Repeater {
      model: root.rows
      delegate: ColumnLayout {
        required property var modelData
        Layout.fillWidth: true
        spacing: 3
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
        RowLayout {
          Layout.fillWidth: true
          TaskText {
            Layout.fillWidth: false
            Layout.alignment: Qt.AlignTop
            text: "#" + modelData.sequence
            font.bold: true
            color: Theme.aqua
          }
          TaskText {
            objectName: "eventMessage" + modelData.sequence
            text: modelData.text
            font.bold: true
          }
        }
        TaskText {
          readonly property string parameter: modelData.param ?? ""
          text: "事件 " + modelData.eventId + (parameter.length ? "　·　参数 " + parameter : "")
          font.pixelSize: 14
          color: Theme.muted
        }
      }
    }
  }

  ColumnLayout {
    Layout.fillWidth: true
    Layout.preferredWidth: 3
    Layout.minimumWidth: 0
    Layout.alignment: Qt.AlignTop
    spacing: 14
    ReadingGroup {
      heading: "最近一次判罚"
      summaryId: "penaltyStatus"
      summary: root.ready ? root.viewModel.penaltyStatusText : "等待身份"
      summaryColor: root.penalty.received ? Theme.amber : Theme.muted
      TaskText {
        visible: root.penalty.received === true
        text: "类型 " + (root.penalty.penaltyType ?? "—") + "　·　" + root.viewModel.penaltySummary
      }
      TaskText {
        text: "报文未指定受罚对象。效果时长按原值显示，起止时间以裁判系统为准。"
        color: Theme.muted
        font.pixelSize: 14
      }
    }
    ReadingGroup {
      heading: "全局特殊机制"
      summaryId: "mechanismStatus"
      summary: root.ready ? root.viewModel.mechanismStatusText : "等待身份"
      TaskText {
        objectName: "mechanismSummary"
        text: root.ready ? root.viewModel.mechanismSummary : ""
        visible: text.length > 0
      }
    }
  }
}
