import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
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
  readonly property bool hasStartupError: viewModel.startupError.length > 0

  width: 1280
  height: 800
  minimumWidth: 640
  minimumHeight: 480
  visible: true
  title: "RM27 Client"
  color: "#111923"
  palette.windowText: "#17243b"
  palette.text: "#17243b"
  palette.buttonText: "#17243b"
  palette.highlight: "#2563eb"

  readonly property bool hasField: viewModel.infantrySeat || viewModel.commanderSeat
  readonly property int fieldPageIndex: 2
  readonly property bool compactField: tabs.currentIndex === fieldPageIndex && height < 600
  readonly property bool headerError: compactField && hasStartupError
  property bool detailsOpen: viewModel.preview
  property bool settingsFront: !viewModel.preview
  readonly property bool detailsVisible: detailsOpen && !settingsFront

  property bool controllerOpen: false
  property string sheet: ""
  property bool returnToSettings: false
  readonly property bool operatorSeat: viewModel.heavySeat || viewModel.commanderSeat
  readonly property bool shortcutFocus: active && !displays.choosing && !(activeFocusItem instanceof TextInput)
                                        && !(activeFocusItem instanceof TextEdit) && !(activeFocusItem instanceof ComboBox)
  onDetailsOpenChanged: if (!detailsOpen) sheet = ""

  function openSheet(name) {
    returnToSettings = detailsOpen
    sheet = name
    settingsFront = true
    detailsOpen = true
  }

  function closeSheet() {
    sheet = ""
    if (!returnToSettings)
      detailsOpen = false
  }

  function showPermissions() {
    if (!operatorSeat || controllerOpen || sheet || battle.taskOpen)
      return
    viewModel.requestBusinessAction()
    openSheet("permissions")
  }

  function showController() {
    if (!controller || !viewModel.heavySeat)
      return
    detailsOpen = false
    controllerOpen = !controllerOpen
  }

  function toggleDetails() {
    if (controllerOpen) {
      controllerOpen = false
      return
    }
    if (viewModel.preview) {
      tabs.currentIndex = tabs.currentIndex === 0 ? 1 : 0
      return
    }
    if (!detailsOpen)
      settingsFront = true
    detailsOpen = !detailsOpen
  }

  Shortcut {
    sequence: "P"
    autoRepeat: false
    enabled: root.shortcutFocus
    onActivated: root.toggleDetails()
  }

  // 步兵不实例化本席许可快捷键。编辑与确认期间不切走当前操作。
  Loader {
    active: root.operatorSeat
    sourceComponent: Item {
      Shortcut {
        sequence: "F6"
        autoRepeat: false
        enabled: root.shortcutFocus && !root.controllerOpen && !root.detailsVisible
                 && !root.sheet && !battle.taskOpen
        onActivated: root.showPermissions()
      }
    }
  }

  BattlePage {
    id: battle
    anchors.fill: parent
    visible: !root.viewModel.preview
    enabled: !root.detailsOpen && !root.controllerOpen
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
    overlay: !root.detailsOpen
    viewModel: root.viewModel
    controller: root.controller
    onShowController: root.showController()
    detailsOpen: root.controllerOpen || (root.viewModel.preview ? tabs.currentIndex !== 0 : root.detailsOpen)
    onToggleDetails: root.toggleDetails()
  }

  // 保留同一组选屏控件，关闭设置再打开时仍能恢复进入全屏前的窗口状态。
  DisplayControls {
    id: displays
    parent: settings.item?.displaySlot ?? previewDisplay
    targetWindow: root
    displayMetrics: root.displayMetrics
  }

  Loader {
    id: settings
    anchors.fill: parent
    anchors.bottomMargin: sessionBar.height
    active: root.detailsOpen && root.settingsFront && !root.sheet
    focus: active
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

  Loader {
    anchors.fill: parent
    anchors.bottomMargin: sessionBar.height
    active: root.sheet === "readings"
    focus: active
    sourceComponent: WorkbenchDetails {
      viewModel: root.viewModel
      identity: sessionBar.identityText()
      onDismissed: root.closeSheet()
      onShowMore: {
        tabs.currentIndex = 0
        root.settingsFront = false
        root.sheet = ""
      }
    }
  }

  Loader {
    anchors.fill: parent
    anchors.bottomMargin: sessionBar.height
    active: root.sheet === "diagnostics"
    focus: active
    sourceComponent: DiagnosticsPage {
      viewModel: root.viewModel
      onDismissed: root.closeSheet()
    }
  }

  Loader {
    anchors.fill: parent
    anchors.bottomMargin: sessionBar.height
    active: root.sheet === "checks"
    focus: active
    sourceComponent: SelfCheckPanel {
      indicators: battle.indicators
      viewModel: root.viewModel
      onDismissed: root.closeSheet()
    }
  }

  Loader {
    anchors.fill: parent
    anchors.bottomMargin: sessionBar.height
    active: root.operatorSeat && root.sheet === "permissions"
    focus: active
    sourceComponent: PermissionSheet {
      viewModel: root.viewModel
      identity: sessionBar.identityText()
      onDismissed: root.closeSheet()
    }
  }

  Rectangle {
    anchors.fill: parent
    anchors.bottomMargin: sessionBar.height
    visible: root.detailsVisible
    color: "#f3f5f9"
  }

  ColumnLayout {
    visible: root.detailsVisible
    anchors.fill: parent
    anchors.leftMargin: 24
    anchors.rightMargin: 24
    anchors.topMargin: root.compactField ? 8 : 24
    anchors.bottomMargin: sessionBar.height + 6
    spacing: root.compactField ? 6 : 16

    RowLayout {
      Layout.fillWidth: true
      Label {
        visible: !root.headerError && root.width >= 1000
        text: "RM27 Client"
        font.pixelSize: root.compactField ? 22 : 28
        font.bold: true
      }
      // 页眉只放简短警告，悬停可查看完整路径。
      Label {
        objectName: "fieldStartupError"
        Accessible.id: objectName
        Accessible.name: text + "：" + root.viewModel.startupError
        visible: root.headerError
        text: "启动配置或日志错误"
        color: "#b42318"
        font.bold: true
        ToolTip.visible: visible && errorHover.hovered
        ToolTip.text: root.viewModel.startupError
        HoverHandler { id: errorHover }
      }
      Item { Layout.fillWidth: true }
      Rectangle {
        visible: root.viewModel.preview
        Layout.preferredWidth: 310
        Layout.preferredHeight: previewDisplay.implicitHeight + 12
        color: "#1e2427"
        ColumnLayout {
          id: previewDisplay
          anchors.fill: parent
          anchors.margins: 6
        }
      }
    }

    Label {
      Layout.fillWidth: true
      objectName: "startupErrorLabel"
      visible: !root.headerError && root.hasStartupError
      text: "启动配置或日志错误：\n" + root.viewModel.startupError
      color: "#b42318"
      wrapMode: Text.WrapAnywhere
      // 异常路径可能很长，限制占用高度，避免把导航挤出窗口。
      maximumLineCount: 4
      elide: Text.ElideRight
      ToolTip.visible: errorMouse.containsMouse && visible
      ToolTip.text: root.viewModel.startupError
      MouseArea {
        id: errorMouse
        anchors.fill: parent
        hoverEnabled: true
      }
    }

    Label {
      objectName: "logWriteWarning"
      Accessible.id: objectName
      visible: root.viewModel.logWriteError.length > 0
      text: "日志已停写，仍可操作。请在运行信息查看原因。"
      color: "#b42318"
      font.bold: true
    }

    TabBar {
      id: tabs
      Layout.fillWidth: true
      TabButton {
        objectName: "overviewTab"
        text: "工作台明细"
      }
      TabButton {
        objectName: "diagnosticsTab"
        text: "运行信息"
      }
      Repeater {
        model: root.hasField ? 1 : 0
        TabButton {
          objectName: "fieldTab"
          Accessible.id: objectName
          text: "场地地图"
        }
      }
    }
    StackLayout {
      Layout.fillWidth: true
      Layout.fillHeight: true
      currentIndex: tabs.currentIndex
      // 收起后释放编辑态，任何页面均不得自行创建视频接收端。
      Loader {
        active: root.detailsVisible && tabs.currentIndex === 0
        sourceComponent: OverviewPage {
          viewModel: root.viewModel
          simulationVideo: root.simulationVideo
          controller: root.controller
        }
      }
      Loader {
        active: root.detailsVisible && tabs.currentIndex === 1
        sourceComponent: DiagnosticsPage {
          viewModel: root.viewModel
          onDismissed: tabs.currentIndex = 0
        }
      }
      Loader {
        active: root.detailsVisible && root.hasField && tabs.currentIndex === root.fieldPageIndex
        sourceComponent: FieldPage { viewModel: root.viewModel }
      }
    }
  }

  Loader {
    anchors.fill: parent
    anchors.bottomMargin: sessionBar.height
    active: root.controllerOpen && root.viewModel.heavySeat && root.controller !== null
    focus: active
    sourceComponent: Rectangle {
      color: "#82050a10"
      Shortcut {
        sequence: "Esc"
        autoRepeat: false
        onActivated: root.controllerOpen = false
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
          onDismissed: root.controllerOpen = false
        }
      }
    }
  }
}
