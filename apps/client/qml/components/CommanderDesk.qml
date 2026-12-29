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
  property string task: ""
  readonly property bool busy: task !== ""
  readonly property bool editingMark: markEditor.active
  readonly property bool picking: markEditor.item?.picking ?? false
  readonly property string targetHint: markEditor.item?.targetHint ?? ""
  readonly property string draftGlyph: markEditor.item?.icon ?? ""
  readonly property var draftPoint: markEditor.item?.point ?? null
  readonly property bool popupOpen: markEditor.item?.popupOpen ?? false
  readonly property var lastMark: viewModel.commandStates.mapClick
  readonly property string markAccess: viewModel.sessionReading.mapClickError ?? "请等待当前指挥席身份。"
  spacing: 10

  function pick(metres) {
    if (picking)
      markEditor.item.pick(metres)
  }

  function close() {
    task = ""
    scroll.contentY = 0
  }

  onTaskChanged: scroll.contentY = 0
  onSectionChanged: close()
  onEnabledChanged: if (!enabled) close()
  onVisibleChanged: if (!visible) close()
  Connections {
    target: root.Window.window
    function onActiveChanged() { if (!root.Window.window.active) root.close() }
  }
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.close() }
  }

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
        visible: root.section === 0 && !root.busy
        spacing: 8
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
          text: root.markAccess || "点图只查看坐标。新建草稿后再选目标。"
          color: root.markAccess ? Theme.amber : Theme.muted
          font.pixelSize: 14
        }
        RowLayout {
          Layout.fillWidth: true
          spacing: 8
          GlassButton {
            objectName: "createMark"
            Layout.fillWidth: true
            highlighted: true
            enabled: !root.markAccess
            text: root.lastMark ? "新建标记" : "新建标记草稿"
            onClicked: root.task = "editMark"
          }
          GlassButton {
            objectName: "reviewMark"
            visible: !!root.lastMark
            text: "回执"
            onClicked: root.task = "markReceipt"
          }
        }
      }
      Loader {
        id: markEditor
        Layout.fillWidth: true
        active: root.task === "editMark"
        visible: active
        sourceComponent: MarkEditor {
          viewModel: root.viewModel
          accessError: root.markAccess
          onAbandon: root.close()
          onSubmitted: root.task = "markReceipt"
        }
      }
      ColumnLayout {
        visible: root.task === "markReceipt"
        Layout.fillWidth: true
        spacing: 12
        TaskValue { caption: "标记"; value: "已提交"; ink: Theme.aqua }
        CommandReceipt {
          command: root.lastMark
          actionText: root.lastMark?.parameters?.summary ?? ""
        }
        TaskText {
          visible: !!root.lastMark?.parameters?.recipientHex
          text: "发送字节   " + (root.lastMark?.parameters?.recipientHex ?? "")
          color: Theme.muted
          font.pixelSize: 14
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
        TaskText {
          text: "最近实收  ·  " + [root.target.kindText, root.target.target, root.target.icon].filter(Boolean).join("  ")
          visible: !!root.target.kindText
          color: Theme.amber
        }
        TaskText {
          visible: root.lastMark?.observation !== "observed"
          text: "同步只用于比对内容，无法确认对方是否已读。"
          color: Theme.muted
          font.pixelSize: 14
        }
        GlassButton {
          objectName: "backToMarks"
          Layout.fillWidth: true
          text: "返回标记"
          onClicked: root.close()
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
    visible: !!root.video && !root.busy
    text: root.video?.showingFrame ? "指挥席收到的图传  ·  图源待核"
                                   : root.video?.warning ?? ""
    color: root.video?.expired ? Theme.amber : Theme.muted
    font.pixelSize: 14
    maximumLineCount: 2
    elide: Text.ElideRight
  }
  Item {
    id: preview
    visible: !root.busy && root.video?.showingFrame === true
    Layout.fillWidth: true
    Layout.preferredHeight: Math.min(Math.floor(width * 9 / 16), Math.floor(root.height * 0.32))
    Layout.minimumHeight: 0
    clip: true
  }
}
