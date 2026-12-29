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
  readonly property bool hasStartupError: viewModel.startupError.length > 0

  width: 1280
  height: 800
  minimumWidth: 640
  minimumHeight: 480
  visible: true
  title: "RM27 Client"
  color: "#f3f5f9"
  palette.windowText: "#17243b"
  palette.text: "#17243b"
  palette.buttonText: "#17243b"
  palette.highlight: "#2563eb"

  // 小窗口看地图时压缩页眉，保留地图与读数的高度。
  readonly property bool hasField: viewModel.infantrySeat || viewModel.commanderSeat
  readonly property int fieldPageIndex: 2
  readonly property bool compactField: tabs.currentIndex === root.fieldPageIndex && height < 600
  readonly property bool headerError: compactField && hasStartupError
  property int returnPage: 0

  function toggleDetails() {
    if (tabs.currentIndex === 1) {
      tabs.currentIndex = returnPage
    } else {
      returnPage = tabs.currentIndex
      tabs.currentIndex = 1
    }
  }

  Shortcut {
    sequence: "P"
    autoRepeat: false
    enabled: root.active && !(root.activeFocusItem instanceof TextInput)
             && !(root.activeFocusItem instanceof TextEdit) && !(root.activeFocusItem instanceof ComboBox)
    onActivated: root.toggleDetails()
  }

  SessionBar {
    id: sessionBar
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    viewModel: root.viewModel
    detailsOpen: tabs.currentIndex === 1
    onToggleDetails: root.toggleDetails()
  }

  ColumnLayout {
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
      DisplayControls {
        targetWindow: root
        displayMetrics: root.displayMetrics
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
        text: "工作台"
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
      // 切到运行信息时仍保留视频控件，确保交付统计连续。
      OverviewPage {
        viewModel: root.viewModel
        simulationVideo: root.simulationVideo
        controller: root.controller
      }
      DiagnosticsPage { viewModel: root.viewModel }
      Loader {
        active: root.hasField && tabs.currentIndex === root.fieldPageIndex
        sourceComponent: FieldPage { viewModel: root.viewModel }
      }
    }
    Label {
      Layout.fillWidth: true
      objectName: "sessionNotices"
      Accessible.id: objectName
      readonly property var notices: root.viewModel.sessionNotices
      text: notices.map(row => row.text).join("   ·   ")
      color: notices.some(row => row.warning) ? "#9a3412" : "#526078"
      font.bold: notices.some(row => row.warning)
      wrapMode: Text.Wrap
      font.pixelSize: 13
    }
  }
}
