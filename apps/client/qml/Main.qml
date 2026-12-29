pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "pages"
import "components"

ApplicationWindow {
  id: root
  required property ClientViewModel viewModel
  property QtObject simulationVideo: null
  property QtObject controller: null
  property QtObject displayMetrics: null
  property var connectionParameters: ({})

  width: 1280
  height: 800
  minimumWidth: 640
  minimumHeight: 480
  visible: true
  title: "RM27 Client"
  color: "#111923"

  // 一次只挂一个设置页。从 P 进入的明细返回设置，直接用 F6 进入则回工作台。
  property string sheet: ""
  property bool returnToSettings: false
  readonly property bool operatorSeat: viewModel.heavySeat || viewModel.commanderSeat
  // 编辑和确认时只留本任务的快捷键。点击设置仍可主动离开并清空未发输入。
  readonly property bool settingsKeyEnabled: !battle.taskOpen && !displays.choosing
                                            && !controllerPage.item?.shortcutBusy
                                            && readings.item?.escapeEnabled !== false
                                            && !(activeFocusItem instanceof TextInput)
                                            && !(activeFocusItem instanceof TextEdit)
                                            && !(activeFocusItem instanceof ComboBox)
  readonly property bool canShowPermissions: operatorSeat && !battle.taskOpen && (!sheet || sheet === "settings")

  function openSheet(name) {
    returnToSettings = sheet === "settings"
    sheet = name
  }

  function closeSheet() {
    sheet = returnToSettings ? "settings" : ""
    returnToSettings = false
  }

  function showPermissions() {
    if (!canShowPermissions)
      return
    viewModel.requestBusinessAction()
    openSheet("permissions")
  }

  function showController() {
    if (!controller || !viewModel.heavySeat)
      return
    if (sheet === "controller")
      closeSheet()
    else
      openSheet("controller")
  }

  function toggleDetails() {
    returnToSettings = false
    sheet = sheet ? "" : viewModel.preview ? "diagnostics" : "settings"
  }

  Shortcut {
    sequence: "P"
    autoRepeat: false
    enabled: root.active && root.settingsKeyEnabled
    onActivated: root.toggleDetails()
  }
  Loader {
    active: root.operatorSeat
    sourceComponent: Item {
      Shortcut {
        sequence: "F6"
        autoRepeat: false
        enabled: root.active && root.settingsKeyEnabled && root.canShowPermissions
        onActivated: root.showPermissions()
      }
    }
  }

  // 工作台保留唯一的图传播放端。打开设置禁用工作台交互，让任务页收回草稿。
  BattlePage {
    id: battle
    settingsKeyEnabled: root.settingsKeyEnabled
    anchors.fill: parent
    visible: !root.viewModel.preview
    enabled: visible && !root.sheet
    controller: root.controller
    onShowController: root.showController()
    onShowDetails: root.toggleDetails()
    viewModel: root.viewModel
    simulationVideo: root.simulationVideo
    identityText: sessionBar.identityText()
    footerHeight: sessionBar.height
  }

  SessionBar {
    id: sessionBar
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    overlay: !root.viewModel.preview && !root.sheet
    viewModel: root.viewModel
    controller: root.controller
    onShowController: root.showController()
    detailsOpen: !!root.sheet
    indicators: battle.indicators
    onShowChecksRequested: root.openSheet("checks")
    onToggleDetails: root.toggleDetails()
  }

  // 保留同一组选屏控件，关闭设置再打开时仍能恢复进入全屏前的窗口状态。
  Item { id: parkedControls; visible: false }
  DisplayControls {
    id: displays
    parent: settings.item?.displaySlot ?? preview.item?.displaySlot ?? parkedControls
    targetWindow: root
    displayMetrics: root.displayMetrics
  }

  component PageLoader: Loader {
    anchors.fill: parent
    anchors.bottomMargin: sessionBar.height
    focus: active
    visible: active
  }
  PageLoader {
    id: preview
    active: root.viewModel.preview && !root.sheet
    sourceComponent: PreviewPage {
      viewModel: root.viewModel
      onDiagnosticsRequested: root.toggleDetails()
    }
  }
  PageLoader {
    id: settings
    active: root.sheet === "settings"
    sourceComponent: RuntimeSettings {
      viewModel: root.viewModel
      choosingDisplay: displays.choosing
      parameters: root.connectionParameters
      indicators: battle.indicators
      controller: root.controller
      identityText: sessionBar.identityText()
      identityAlarm: sessionBar.identityAlarm
      targetName: sessionBar.team + " · " + (sessionBar.session.target ?? "") + "   "
                  + root.viewModel.configuredRobotId
      onShowPermissions: root.showPermissions()
      onShowChecks: root.openSheet("checks")
      onDismissed: root.toggleDetails()
      onShowController: root.showController()
      onShowReadings: root.openSheet("readings")
      onShowDiagnostics: root.openSheet("diagnostics")
    }
  }
  PageLoader {
    id: readings
    active: root.sheet === "readings"
    sourceComponent: WorkbenchDetails {
      viewModel: root.viewModel
      identity: sessionBar.identityText()
      onDismissed: root.closeSheet()
    }
  }
  PageLoader {
    active: root.sheet === "diagnostics"
    sourceComponent: DiagnosticsPage {
      viewModel: root.viewModel
      onDismissed: root.closeSheet()
    }
  }
  PageLoader {
    active: root.sheet === "checks"
    sourceComponent: SelfCheckPanel {
      indicators: battle.indicators
      viewModel: root.viewModel
      onDismissed: root.closeSheet()
    }
  }
  PageLoader {
    active: root.operatorSeat && root.sheet === "permissions"
    sourceComponent: PermissionSheet {
      viewModel: root.viewModel
      identity: sessionBar.identityText()
      onDismissed: root.closeSheet()
    }
  }
  PageLoader {
    id: controllerPage
    active: root.sheet === "controller" && root.viewModel.heavySeat && root.controller !== null
    sourceComponent: Rectangle {
      readonly property bool shortcutBusy: controls.choosing || controls.manualOpen
      color: "#82050a10"
      // 下拉菜单自己处理 Esc。手动输入退出时只清除当前未发字节。
      Shortcut {
        sequence: "Esc"
        enabled: !controls.choosing
        autoRepeat: false
        onActivated: {
          if (controls.manualOpen)
            controls.manualOpen = false
          else
            root.closeSheet()
        }
      }
      FocusScroll {
        anchors.centerIn: parent
        width: Math.min(1130, parent.width - 30)
        height: Math.min(parent.height - 24, contentHeight)
        contentHeight: controls.implicitHeight + 24
        ControllerPanel {
          id: controls
          x: 12
          y: 12
          width: parent.width - 24
          monitor: root.controller
          viewModel: root.viewModel
          onDismissed: root.closeSheet()
        }
      }
    }
  }
}
