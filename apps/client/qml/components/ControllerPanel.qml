pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

Pane {
  id: root
  required property QtObject monitor
  required property ClientViewModel viewModel
  readonly property bool canUseManual: !monitor.forwarding && viewModel.canSendHeavyControl
                                       && !!viewModel.draftContext && viewModel.heavySeat
  property bool manualOpen: false
  onCanUseManualChanged: if (!canUseManual) manualOpen = false
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.manualOpen = false }
  }
  Connections {
    target: root.Window.window
    function onActiveChanged() { if (!root.Window.window.active) root.manualOpen = false }
  }
  property bool portListEmpty: false
  signal dismissed()
  readonly property bool wide: availableWidth >= 970
  padding: 16
  background: GlassPanel {}

  Component.onCompleted: {
    const current = monitor.settings
    if (current.name) {
      portName.text = current.name
      baud.text = current.baud
      dataBits.currentIndex = dataBits.find(String(current.dataBits))
      parity.currentIndex = ["N", "O", "E"].indexOf(current.parity)
      stopBits.currentIndex = stopBits.find(String(current.stopBits))
      header.text = current.header
      tail.text = current.tail
      timeout.text = String(current.timeoutMs)
    }
  }

  function selectPort()
  {
    const names = monitor.portNames()
    portListEmpty = names.length === 0
    if (names.length === 1) {
      portName.text = names[0]
    } else if (names.length > 1) {
      portChoices.model = names
      portMenu.open()
    }
  }

  component Caption: Label {
    font.family: Theme.bodyFont
    font.pixelSize: 14
    color: Theme.muted
    textFormat: Text.PlainText
  }

  component Line: Caption {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Accessible.id: objectName
    Accessible.name: text
    wrapMode: Text.Wrap
  }

  component Heading: Caption {
    font.pixelSize: 16
    font.bold: true
    color: Theme.white
  }

  component Setting: GlassField {
    Layout.fillWidth: true
    Layout.preferredWidth: 1
    Layout.minimumWidth: 72
    enabled: !root.monitor.busy
    font.pixelSize: 15
  }

  component SerialOption: ComboBox {
    id: option
    Layout.fillWidth: true
    Layout.minimumWidth: 80
    Layout.preferredWidth: 1
    implicitHeight: 36
    enabled: !root.monitor.busy
    font.family: Theme.bodyFont
    font.pixelSize: 14
    palette.button: "#182326"
    palette.buttonText: Theme.white
    palette.window: "#182326"
    palette.text: Theme.white
    palette.highlight: "#17515b"
    palette.highlightedText: Theme.white
    contentItem: Caption {
      leftPadding: 8
      rightPadding: 20
      text: option.displayText
      color: option.enabled ? Theme.white : Theme.muted
      verticalAlignment: Text.AlignVCenter
    }
    indicator: Caption {
      x: option.width - width - 8
      anchors.verticalCenter: parent.verticalCenter
      text: "▾"
    }
    background: Rectangle {
      radius: 2
      color: "#85070e11"
      border.color: option.visualFocus ? Theme.aqua : "#586367"
    }
  }

  ColumnLayout {
    width: root.availableWidth
    spacing: 12
    RowLayout {
      Layout.fillWidth: true
      Heading { text: "自定义控制器"; font.pixelSize: 19 }
      Item { Layout.fillWidth: true }
      Caption {
        text: root.monitor.forwarding ? "●  转发已启用" : root.monitor.online ? "●  只读采集" : "○  未连接"
        color: root.monitor.forwarding ? Theme.aqua : root.monitor.online ? Theme.white : Theme.muted
      }
      GlassButton {
        objectName: "closeController"
        Layout.preferredHeight: 32
        text: "返回  Esc"
        onClicked: root.dismissed()
      }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.rule }

    GridLayout {
      Layout.fillWidth: true
      columns: root.wide ? 3 : 1
      columnSpacing: 24
      rowSpacing: 16

      ColumnLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 335
        Layout.fillHeight: root.wide
        Layout.alignment: Qt.AlignTop
        spacing: 8
        Heading { text: "USB 串口" }
        RowLayout {
          Layout.fillWidth: true
          Setting {
            id: portName
            objectName: "controllerPortName"
            Accessible.name: "串口名"
            placeholderText: "COM 号"
            onTextEdited: root.portListEmpty = false
          }
          GlassButton {
            objectName: "controllerScan"
            enabled: !root.monitor.busy
            text: "扫描"
            onClicked: root.selectPort()
            Menu {
              id: portMenu
              y: parent.height
              Instantiator {
                id: portChoices
                model: []
                delegate: MenuItem {
                  required property string modelData
                  text: modelData
                  onTriggered: portName.text = modelData
                }
                onObjectAdded: (index, object) => portMenu.insertItem(index, object)
                onObjectRemoved: (index, object) => portMenu.removeItem(object)
              }
            }
          }
          Setting {
            id: baud
            objectName: "controllerBaud"
            Accessible.name: "波特率"
            placeholderText: "波特率"
            text: "115200"
            ToolTip.visible: hovered
            ToolTip.text: "RM26 控制器接口参考值，可按固件修改"
          }
        }
        RowLayout {
          Layout.fillWidth: true
          SerialOption {
            id: dataBits
            Accessible.name: "数据位"
            model: ["8", "7"]
            displayText: currentText + " 数据位"
          }
          SerialOption {
            id: parity
            Accessible.name: "校验位"
            model: ["N 无校验", "O 奇校验", "E 偶校验"]
          }
          SerialOption {
            id: stopBits
            Accessible.name: "停止位"
            model: ["1", "2"]
            displayText: currentText + " 停止位"
          }
        }
        Line {
          objectName: "controllerPortStatus"
          text: root.portListEmpty && !root.monitor.busy ? "未发现串口，可手填 COM 号或检查 USB 连接。"
                                                         : root.monitor.status
          color: root.monitor.online ? Theme.aqua : root.portListEmpty ? Theme.amber : Theme.muted
        }
        Item { Layout.fillHeight: true }
        GlassButton {
          objectName: "controllerPortSwitch"
          Layout.fillWidth: true
          text: root.monitor.busy ? "关闭串口" : "只读打开"
          highlighted: !root.monitor.busy
          enabled: root.viewModel.active || root.monitor.busy
          onClicked: {
            root.portListEmpty = false
            if (root.monitor.busy) {
              root.monitor.close()
            } else {
              root.monitor.openBoardLink(portName.text, baud.text, Number(dataBits.currentText),
                                         parity.currentText.charAt(0), Number(stopBits.currentText),
                                         header.text, tail.text, timeout.text)
            }
          }
        }
      }

      ColumnLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 330
        Layout.fillHeight: root.wide
        Layout.alignment: Qt.AlignTop
        spacing: 8
        Heading { text: "输入帧 · BoardLink" }
        GridLayout {
          Layout.fillWidth: true
          columns: 3
          rowSpacing: 6
          Caption { text: "帧头 HEX" }
          Caption { text: "帧尾 HEX" }
          Caption { text: "超时 ms" }
          Setting {
            id: header
            objectName: "controllerHeader"
            Accessible.name: "帧头十六进制"
            placeholderText: "自动"
          }
          Setting {
            id: tail
            objectName: "controllerTail"
            Accessible.name: "帧尾十六进制"
            placeholderText: "自动"
          }
          Setting {
            id: timeout
            objectName: "controllerTimeout"
            Accessible.name: "有效帧超时毫秒"
            text: String(root.monitor.defaultTimeoutMs)
          }
        }
        Line {
          objectName: "controllerFrameStatus"
          text: root.monitor.frameStatus
          color: root.monitor.validFrame ? Theme.aqua : root.monitor.online ? Theme.amber : Theme.muted
        }
        Item { Layout.fillHeight: true }
      }

      ColumnLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 295
        Layout.fillHeight: root.wide
        Layout.alignment: Qt.AlignTop
        spacing: 8
        Heading { text: "服务器上行 · CustomControl" }
        Line {
          objectName: "controllerForwardStatus"
          text: root.monitor.forwardStatus
          color: root.monitor.forwarding ? Theme.aqua : Theme.white
        }
        Line { text: "只发新帧的数据段。失焦、超时或断线后停发，恢复后需重新确认。" }
        Item { Layout.fillHeight: true }
        GlassButton {
          objectName: "controllerStart"
          Layout.fillWidth: true
          visible: !root.monitor.forwarding
          enabled: root.monitor.canForward && !root.manualOpen
          highlighted: enabled
          text: "确认头尾并转发"
          onClicked: root.monitor.startForwarding()
        }
        GlassButton {
          objectName: "controllerStop"
          Layout.fillWidth: true
          visible: root.monitor.forwarding
          accent: Theme.amber
          highlighted: true
          text: "停止转发"
          onClicked: root.monitor.stopForwarding()
        }
      }
    }

    Rectangle { visible: root.monitor.online; Layout.fillWidth: true; implicitHeight: 1; color: Theme.rule }
    Line {
      objectName: "controllerDataPreview"
      visible: root.monitor.online
      color: root.monitor.validFrame ? Theme.white : Theme.muted
      text: root.monitor.dataPreview
      font.family: Theme.bodyFont
      font.pixelSize: 15
    }

    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.rule }
    RowLayout {
      Layout.fillWidth: true
      spacing: 14
      GlassButton {
        objectName: "toggleManualControl"
        enabled: root.canUseManual
        text: root.manualOpen ? "收起并清空" : "手动联调"
        selected: root.manualOpen
        onClicked: root.manualOpen = !root.manualOpen
      }
      Line {
        text: root.monitor.forwarding ? "控制器正在转发，手动输入已锁定。"
              : root.manualOpen ? "仅供已隔离机械动作的联调使用。核对后单发一次，收起后方可启用串口转发。"
              : root.viewModel.heavyControlText
        color: root.manualOpen ? Theme.amber : Theme.muted
      }
    }
    Loader {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      active: root.manualOpen && root.canUseManual
      visible: active
      sourceComponent: ManualControl { viewModel: root.viewModel }
    }
  }
}
