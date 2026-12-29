import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

Rectangle {
  id: root
  required property ClientViewModel viewModel
  required property var parameters
  required property QtObject indicators
  required property QtObject controller
  required property string identityText
  required property bool identityAlarm
  required property string targetName
  required property bool choosingDisplay
  readonly property alias displaySlot: outputs
  readonly property real zoom: Math.min(1.6, Math.max(1, Math.min(width / 1280, height / 680)))
  readonly property bool stacked: panel.width < 920
  signal dismissed()
  signal showReadings()
  signal showDiagnostics()
  signal showController()
  signal showPermissions()
  signal showChecks()
  color: "#6b090d12"
  Accessible.role: Accessible.Dialog
  Accessible.name: "设置面板"

  Shortcut {
    sequence: "Esc"
    enabled: root.visible && !root.choosingDisplay
    autoRepeat: false
    onActivated: root.dismissed()
  }

  component Section: Frame {
    id: section
    required property string heading
    property bool checks: false
    default property alias rows: stack.data
    Layout.fillWidth: true
    Layout.fillHeight: true
    Layout.preferredWidth: 1
    Layout.minimumWidth: 0
    padding: 17
    background: Rectangle {
      color: "#17050809"
      radius: 2
      border.color: "#41a9b0b1"
    }
    contentItem: ColumnLayout {
      id: stack
      spacing: 10
      RowLayout {
        Layout.fillWidth: true
        TaskText {
          text: section.heading
          font.pixelSize: 18
          font.bold: true
        }
        GlassButton {
          visible: section.checks
          objectName: section.checks ? "openSelfCheck" : ""
          text: "逐项查看"
          implicitWidth: 100
          onClicked: root.showChecks()
        }
      }
    }
  }

  GlassPanel {
    id: panel
    anchors.centerIn: parent
    scale: root.zoom
    width: Math.min(1068, root.width / scale - 36)
    height: Math.min(root.height / scale - 26, pages.contentHeight + 28)

    FocusScroll {
      id: pages
      anchors.fill: parent
      anchors.margins: 14
      contentHeight: fields.implicitHeight + 12
      ColumnLayout {
        id: fields
        x: 10
        y: 6
        width: parent.width - 20
        spacing: 17

        RowLayout {
          Layout.fillWidth: true
          spacing: 18
          TaskText {
            Layout.fillWidth: false
            text: "设置面板"
            font.pixelSize: 23
            font.letterSpacing: 1
            font.bold: true
          }
          TaskText { text: root.targetName; color: Theme.muted }
          GlassButton {
            objectName: "closeRuntimeSettings"
            text: "P　关闭面板"
            implicitWidth: 137
            onClicked: root.dismissed()
          }
        }

        GridLayout {
          Layout.fillWidth: true
          columns: root.stacked ? 1 : 3
          columnSpacing: 18
          rowSpacing: 12

          Section {
            heading: "接收自检"
            checks: true
            TaskValue {
              caption: "MQTT"
              value: root.indicators.brokerText
              ink: root.indicators.online ? Theme.aqua : Theme.amber
            }
            TaskValue {
              caption: "获准订阅"
              value: root.indicators.subscriptionText
              ink: root.indicators.subscribed === root.indicators.topics.length && root.indicators.online
                   ? Theme.white : Theme.amber
            }
            TaskValue {
              caption: "本机身份"
              value: root.identityText
              ink: root.identityAlarm ? Theme.amber : Theme.white
            }
            TaskValue {
              caption: "图传"
              value: root.indicators.videoLive ? "画面更新中" : root.indicators.videoText
              ink: root.indicators.videoLive || !root.viewModel.videoReception ? Theme.white : Theme.amber
            }
            Item { Layout.fillHeight: true }
            SourceControls {
              Layout.fillWidth: true
              viewModel: root.viewModel
            }
          }

          Section {
            visible: !root.viewModel.heavySeat
            heading: "连接参数"
            TaskValue { caption: "服务器"; value: root.parameters.host ?? "—" }
            TaskValue { caption: "MQTT 端口"; value: String(root.parameters.port ?? "—") }
            TaskValue {
              caption: "本机监听"
              value: root.parameters.videoEnabled ? root.parameters.bindAddress : "未启用"
            }
            TaskValue {
              caption: "UDP 端口"
              value: root.parameters.videoEnabled ? String(root.parameters.videoPort) : "不适用"
            }
            Item { Layout.fillHeight: true }
          }

          Section {
            visible: root.viewModel.heavySeat
            heading: "控制器"
            TaskValue {
              caption: "串口"
              value: root.controller?.online ? "已连接" : "未连接"
              ink: root.controller?.online ? Theme.aqua : Theme.amber
            }
            TaskValue { caption: "输入"; value: root.controller?.validFrame ? "有效帧" : "无有效帧" }
            TaskValue { caption: "上行转发"; value: root.controller?.forwarding ? "已启用" : "未启用" }
            Item { Layout.fillHeight: true }
            GlassButton {
              objectName: "settingsController"
              text: "控制器明细"
              Layout.fillWidth: true
              enabled: !!root.controller
              onClicked: root.showController()
            }
          }

          Section {
            heading: "图传与显示"
            TaskText {
              text: root.indicators.stopped ? "数据源已停止 · 启动后重新接收"
                    : root.indicators.videoLive ? root.indicators.videoText
                    : root.viewModel.videoReception ? "等待有效画面" : "图传未启用"
            }
            TaskText {
              visible: root.viewModel.videoReception && !root.indicators.stopped
              text: root.viewModel.videoPresentationRateText || "等待控件交付"
            }
            TaskText {
              visible: root.viewModel.videoReception
              text: root.viewModel.commanderSeat ? "按接收来源显示，保持画面比例。"
                                                : "保持画面比例。相机未标定，参考线隐藏。"
              color: Theme.muted
              font.pixelSize: 14
            }
            Item { Layout.fillHeight: true }
            ColumnLayout {
              id: outputs
              Layout.fillWidth: true
            }
          }
        }

        RowLayout {
          Layout.fillWidth: true
          spacing: 12
          Loader {
            active: root.viewModel.heavySeat || root.viewModel.commanderSeat
            visible: active
            sourceComponent: GlassButton {
              objectName: "competitionActionButton"
              text: "本机许可   F6"
              implicitWidth: 134
              onClicked: root.showPermissions()
            }
          }
          TaskText {
            text: root.viewModel.infantrySeat ? "步兵只读 · 赛事操作请使用官方端" : ""
            color: Theme.muted
            font.pixelSize: 14
          }
          GlassButton {
            objectName: "runtimeOverview"
            text: "工作台明细"
            implicitWidth: 124
            onClicked: root.showReadings()
          }
          GlassButton {
            objectName: "runtimeDiagnostics"
            text: "运行诊断"
            implicitWidth: 124
            onClicked: root.showDiagnostics()
          }
          GlassButton {
            objectName: "runtimeReturn"
            text: "返回"
            implicitWidth: 110
            highlighted: true
            onClicked: root.dismissed()
          }
        }
      }
    }
  }
}
