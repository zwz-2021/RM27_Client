import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "Theme.js" as Theme

Item {
  id: root
  required property ClientViewModel viewModel
  required property real hudScale
  required property real topInset
  required property real bottomInset
  property string task: ""
  readonly property bool opened: task !== ""
  readonly property bool ready: viewModel.heavySeat && viewModel.sessionReading.identityReady === true
                                && !!viewModel.draftContext
  readonly property bool canInspect: ready && viewModel.staticReading.reportsAlive === true
                                     && viewModel.techCoreReading.hasMatchClock === true
  readonly property bool editing: Window.window?.activeFocusItem instanceof TextInput
                                  || Window.window?.activeFocusItem instanceof TextEdit
  readonly property real offset: Math.max(bottomInset + 6, 53 * hudScale)
  readonly property real panelScale: Math.min(1.5, Math.max(0.92, hudScale))

  function close() {
    task = ""
  }

  function toggleAssembly() {
    if (canInspect)
      task = task === "assembly" ? "" : "assembly"
  }

  onCanInspectChanged: if (!canInspect && task === "assembly") close()
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.close() }
  }
  Connections {
    target: root.Window.window
    function onActiveChanged() { if (!root.Window.window.active) root.close() }
  }

  Shortcut {
    sequence: "G"
    enabled: root.canInspect && root.visible && root.enabled && !root.editing
    autoRepeat: false
    onActivated: root.toggleAssembly()
  }
  Shortcut {
    sequence: "Esc"
    enabled: root.opened && root.visible && root.enabled
    autoRepeat: false
    onActivated: root.close()
  }

  TaskPrompt {
    objectName: "openAssembly"
    visible: !root.opened && root.canInspect
    anchors.right: parent.right
    anchors.rightMargin: Math.round(40 * root.hudScale)
    anchors.bottom: parent.bottom
    anchors.bottomMargin: Math.max(root.bottomInset + 6, Math.round(62 * root.hudScale))
    transformOrigin: Item.BottomRight
    scale: root.panelScale
    lead: "检卡待核"
    keyHint: "G"
    text: "打开装配"
    onClicked: root.toggleAssembly()
  }
  Loader {
    active: root.task === "assembly"
    anchors.right: parent.right
    anchors.rightMargin: Math.round(24 * root.hudScale)
    anchors.bottom: parent.bottom
    anchors.bottomMargin: root.offset
    transformOrigin: Item.BottomRight
    scale: root.panelScale
    sourceComponent: TaskWindow {
      title: "科技核心装配"
      width: 325
      maxHeight: Math.min(538, (root.height - root.topInset - root.offset - 6) / root.panelScale)
      onDismissed: root.close()
      AssemblyTask { viewModel: root.viewModel }
    }
  }
}
