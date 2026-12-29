import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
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
  readonly property bool dead: viewModel.staticReading.reportsDeath === true
  readonly property var report: viewModel.respawnReading
  readonly property bool canRespawn: ready && dead && report.available && report.isPendingRespawn === true
  readonly property string progress: (report.currentRespawnProgress ?? "—")
                                     + " / " + (report.totalRespawnProgress ?? "—")
  onCanRespawnChanged: if (!canRespawn && task === "respawn") close()
  readonly property bool withdrawing: dead && viewModel.techCoreReading.motionReported === true
  readonly property bool canInspect: ready && viewModel.techCoreReading.hasMatchClock === true
                                     && (viewModel.staticReading.reportsAlive === true || withdrawing)
  readonly property bool canSupply: ready && viewModel.staticReading.reportsAlive === true
  onCanSupplyChanged: if (!canSupply && task === "supply") close()
  onDeadChanged: close()
  readonly property bool editing: Window.window?.activeFocusItem instanceof TextInput
                                  || Window.window?.activeFocusItem instanceof TextEdit
  readonly property real offset: Math.max(bottomInset + 6, 53 * hudScale)
  readonly property real panelScale: Math.min(1.5, Math.max(1, hudScale))
  // 右下角缩放的原点是任务窗右下。外部提示按可见左边界让位，按钮保留原始尺寸。
  readonly property real panelLeft: opened ? width - panel.anchors.rightMargin - panel.width * panel.scale : width

  function canToggle(name) {
    return visible && enabled && !editing && (!opened || task === name)
  }

  function close() {
    task = ""
  }

  function toggleRespawn() {
    if (canRespawn)
      task = task === "respawn" ? "" : "respawn"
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
    enabled: root.canInspect && root.canToggle("assembly")
    autoRepeat: false
    onActivated: root.toggleAssembly()
  }
  Shortcut {
    sequence: "B"
    enabled: root.canSupply && root.canToggle("supply")
    autoRepeat: false
    onActivated: root.task = root.task === "supply" ? "" : "supply"
  }
  Shortcut {
    sequence: "R"
    enabled: root.canRespawn && root.canToggle("respawn")
    autoRepeat: false
    onActivated: root.toggleRespawn()
  }
  Shortcut {
    sequence: "Esc"
    enabled: root.opened && root.visible && root.enabled
    autoRepeat: false
    onActivated: root.close()
  }

  TaskPrompt {
    objectName: root.canRespawn ? "openRespawn" : "openAssembly"
    visible: !root.opened && (root.canRespawn || root.canInspect)
    anchors.right: parent.right
    anchors.rightMargin: Math.round(40 * root.hudScale)
    anchors.bottom: parent.bottom
    anchors.bottomMargin: Math.max(root.bottomInset + 6, Math.round(62 * root.hudScale))
    transformOrigin: Item.BottomRight
    scale: root.panelScale
    lead: root.canRespawn ? "战亡 · " + root.progress : root.withdrawing ? "战亡 · 撤离待核" : "检卡待核"
    keyHint: root.canRespawn ? "R" : "G"
    accent: root.dead ? Theme.amber : "#aaf5ff"
    text: root.canRespawn ? "查看复活" : root.withdrawing ? "查看装配" : "打开装配"
    onClicked: root.canRespawn ? root.toggleRespawn() : root.toggleAssembly()
  }
  Loader {
    id: panel
    active: root.opened
    anchors.right: parent.right
    anchors.rightMargin: root.width < 780 ? 10 : Math.round(24 * root.hudScale)
    anchors.bottom: parent.bottom
    anchors.bottomMargin: root.offset
    transformOrigin: Item.BottomRight
    scale: root.panelScale
    sourceComponent: TaskWindow {
      title: root.task === "assembly" ? "科技核心装配" : root.task === "respawn" ? "复活" : "资源补给"
      accent: root.task === "respawn" ? Theme.amber : Theme.aqua
      width: 325
      maxHeight: Math.min(538, (root.height - root.topInset - root.offset - 6) / root.panelScale)
      onDismissed: root.close()
      Loader {
        Layout.fillWidth: true
        sourceComponent: root.task === "assembly" ? assembly : root.task === "supply" ? supply
                       : root.task === "respawn" ? respawn : null
        Component {
          id: respawn
          RespawnTask {
            viewModel: root.viewModel
            progress: root.progress
            showWithdrawal: root.withdrawing && root.canInspect
            onWithdraw: root.toggleAssembly()
          }
        }
        Component { id: assembly; AssemblyTask { viewModel: root.viewModel } }
        Component { id: supply; SupplyTask { viewModel: root.viewModel } }
      }
    }
  }
}
