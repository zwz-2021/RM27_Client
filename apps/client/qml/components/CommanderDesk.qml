import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property QtObject video
  readonly property alias videoMount: preview
  readonly property var target: viewModel.fieldMapClick
  readonly property var sentry: viewModel.sentryReading
  readonly property var dart: viewModel.dartReading
  property int section: 0
  spacing: 10

  RowLayout {
    Layout.fillWidth: true
    MapText { text: "指挥手"; font.bold: true; font.pixelSize: 21 }
    Item { Layout.fillWidth: true }
    MapText {
      text: "接入  " + root.viewModel.configuredRobotId
      color: Theme.aqua
      font.pixelSize: 14
      font.bold: true
    }
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 4
    Repeater {
      model: ["标记", "哨兵", "飞镖"]
      delegate: AbstractButton {
        id: tab
        required property string modelData
        required property int index
        objectName: "commanderTab" + index
        Accessible.id: objectName
        Accessible.name: text
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        Layout.preferredHeight: 35
        hoverEnabled: true
        text: modelData
        readonly property bool selected: root.section === index
        contentItem: MapText {
          text: tab.text
          font.bold: true
          color: tab.selected ? Theme.aqua : Theme.white
          horizontalAlignment: Text.AlignHCenter
          verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
          color: tab.hovered ? "#225fb2b9" : "transparent"
          border.width: tab.visualFocus ? 1 : 0
          border.color: Theme.aqua
          Rectangle {
            width: parent.width
            anchors.bottom: parent.bottom
            height: tab.selected ? 2 : 1
            color: tab.selected ? Theme.aqua : Theme.rule
          }
        }
        onClicked: root.section = index
      }
    }
  }

  FocusScroll {
    id: scroll
    Layout.fillWidth: true
    Layout.fillHeight: true
    Layout.minimumHeight: 74
    contentHeight: content.implicitHeight
    ColumnLayout {
      id: content
      width: parent.width - 9
      spacing: 9
      ColumnLayout {
        Layout.fillWidth: true
        visible: root.section === 0
        spacing: 9
        TaskValue {
          caption: "最近实收"
          value: root.target.kindText || root.target.state || "等待身份"
          ink: root.target.kindText ? Theme.amber : Theme.white
        }
        TaskValue { visible: !!value; caption: "接收范围"; value: root.target.scopeText ?? "" }
        TaskText {
          visible: !!text
          text: root.target.recipients ?? ""
          font.pixelSize: 14
          color: root.target.badPadding ? Theme.amber : Theme.muted
        }
        TaskText {
          visible: !!text
          text: [root.target.target, root.target.icon].filter(Boolean).join("  ·  ")
          color: root.target.badIcon || root.target.badPoint ? Theme.amber : Theme.white
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
        TaskText {
          text: "点图只查看坐标。白色十字为本地点选，金色菱形为实收标记。"
          color: Theme.muted
          font.pixelSize: 14
        }
      }
      ColumnLayout {
        Layout.fillWidth: true
        visible: root.section === 1
        spacing: 9
        TaskValue { caption: "己方哨兵"; value: String(root.viewModel.draftField.sentryId ?? "—") }
        TaskValue { caption: "姿态"; value: root.sentry.posture ?? "等待同步" }
        TaskValue { caption: "强化 / 弱化"; value: (root.sentry.powered ?? "—") + " / " + (root.sentry.weakened ?? "—") }
        TaskText { text: root.sentry.modeReport?.text ?? "等待方式同步"; color: Theme.muted }
        TaskText { text: root.viewModel.sentryPositionText; color: Theme.muted; font.pixelSize: 14 }
      }
      ColumnLayout {
        Layout.fillWidth: true
        visible: root.section === 2
        spacing: 9
        TaskValue { caption: "闸门状态"; value: root.dart.gate ?? "等待同步" }
        TaskValue { caption: "实际目标"; value: root.dart.target ?? "等待同步" }
        TaskText { text: root.dart.generated ?? "等待机会同步"; color: Theme.muted }
        TaskText { text: root.viewModel.dartLimitsText; color: Theme.muted; font.pixelSize: 14 }
      }
    }
  }

  MapText {
    Layout.fillWidth: true
    visible: !!root.video
    text: root.video?.showingFrame ? "指挥席收到的图传  ·  图源待核"
                                   : root.video?.warning ?? ""
    color: root.video?.expired ? Theme.amber : Theme.muted
    font.pixelSize: 14
    maximumLineCount: 2
    elide: Text.ElideRight
  }
  Item {
    id: preview
    visible: root.video?.showingFrame === true
    Layout.fillWidth: true
    Layout.preferredHeight: Math.min(Math.floor(width * 9 / 16), Math.floor(root.height * 0.32))
    Layout.minimumHeight: 0
    clip: true
  }
}
