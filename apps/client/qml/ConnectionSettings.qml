import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "components/Theme.js" as Theme

ScrollView {
  id: root
  required property QtObject picker
  property var choice: ({})
  readonly property var form: choice.form || ({})
  property string error: ""
  property bool resetPending: false
  property var pending: null
  readonly property bool editing: !resetPending && !pending
  readonly property bool compact: width < 1030
  readonly property var fields: [host, port, timeout, address, videoPort]
  signal finished()

  function back() {
    if (pending)
      pending = null
    else if (resetPending)
      resetPending = false
    else
      finished()
  }

  Shortcut {
    sequence: "Esc"
    autoRepeat: false
    onActivated: root.back()
  }
  Connections {
    target: root.Window.window
    function onActiveChanged() {
      if (!root.Window.window.active) {
        root.pending = null
        root.resetPending = false
      }
    }
  }

  // 打开时固定一份副本。保存或放弃后由选机页卸载，其他对象不能继承草稿。
  Component.onCompleted: {
    choice = picker.selection
    error = choice.error
  }

  function save() {
    if (pending) {
      pending.form.verified = true
      store(pending.form)
      return
    }
    const actions = []
    const titles = []
    for (let i = 0; i < permissions.count; ++i) {
      const item = permissions.itemAt(i)
      if (item.checked) {
        actions.push(item.modelData.key)
        titles.push(item.modelData.title)
      }
    }
    const values = {
      host: host.text,
      port: port.text,
      timeoutMs: timeout.text,
      bindAddress: address.text,
      videoPort: videoPort.text,
      videoEnabled: videoSwitch.checked,
      actions: actions
    }
    if (actions.length > 0) {
      pending = { form: values, titles: titles.join("、") }
      return
    }
    store(values)
  }

  function store(values) {
    error = picker.saveSettings(choice.token, values)
    pending = null
    if (!error) {
      finished()
      return
    }
    // 校验及字段范围由配置层负责，界面只把焦点送回原字段。
    for (const input of fields) {
      if (input.invalid) {
        input.forceActiveFocus()
        break
      }
    }
  }

  function restoreDefaults() {
    if (!resetPending) {
      resetPending = true
      return
    }
    error = picker.resetSettings(choice.token)
    resetPending = false
    if (!error)
      finished()
  }

  component SettingField: GlassField {
    required property string fieldKey
    Layout.fillWidth: true
    Layout.minimumWidth: 60
    Layout.preferredWidth: 160
    invalid: root.error.includes(fieldKey)
    onTextEdited: root.error = ""
  }

  component Caption: Label {
    font.pixelSize: 15
    color: Theme.muted
  }

  component Section: Pane {
    padding: 16
    Layout.fillWidth: true
    Layout.fillHeight: true
    Layout.minimumWidth: 0
    background: Rectangle {
      radius: 2
      border.color: "#41a9b0b1"
      color: "#17050809"
    }
  }

  component Heading: Label {
    font.bold: true
    font.pixelSize: 17
    color: "white"
    Layout.bottomMargin: 4
  }

  contentWidth: availableWidth
  contentHeight: Math.max(availableHeight, panel.height + 32)
  clip: true
  ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
  background: Rectangle { color: "#6b090d12" }

  GlassPanel {
    id: panel
    width: Math.min(root.compact ? 690 : 1068, root.availableWidth - 36)
    height: body.implicitHeight + 42
    x: Math.round((root.availableWidth - width) / 2)
    y: Math.max(16, Math.round((root.availableHeight - height) / 2))

    ColumnLayout {
      id: body
      x: 24
      y: 21
      width: parent.width - 48
      spacing: 16
      RowLayout {
        spacing: 16
        Heading { text: "高级设置"; font.pixelSize: 23 }
        Label {
          Layout.fillWidth: true
          objectName: "settingsIdentity"
          Accessible.id: objectName
          text: (root.choice.simulation ? "模拟" : "正式") + "    /    " + (root.choice.summary || "")
          color: Theme.muted
          wrapMode: Text.Wrap
          font.pixelSize: 15
        }
      }
      GridLayout {
        visible: !!root.choice.ready
        enabled: root.editing
        Layout.fillWidth: true
        columns: root.compact ? 1 : 3
        columnSpacing: 18
        rowSpacing: 12
        Section {
          Layout.preferredWidth: 205
          contentItem: ColumnLayout {
            spacing: 11
            Heading { text: "接入身份" }
            RowLayout {
              Caption { text: "环境" }
              Item { Layout.fillWidth: true }
              Label { color: Theme.white; text: root.choice.simulation ? "模拟" : "正式" }
            }
            RowLayout {
              Caption { text: "阵营" }
              Item { Layout.fillWidth: true }
              Label {
                color: root.choice.blue ? "#70cbff" : "#ff827d"
                text: root.choice.blue ? "蓝方" : "红方"
              }
            }
            RowLayout {
              Caption { text: "接入编号" }
              Item { Layout.fillWidth: true }
              Label {
                text: root.choice.robotId || "—"
                color: Theme.white
                font.family: Theme.numberFont
                font.pixelSize: 20
              }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.rule }
            Caption {
              Layout.fillWidth: true
              text: "仅保存在本机的当前环境和编号下。不会更改系统网卡。"
              wrapMode: Text.Wrap
              font.pixelSize: 14
              lineHeight: 1.26
            }
            Item { Layout.fillHeight: true }
          }
        }
        Section {
          Layout.preferredWidth: 402
          contentItem: ColumnLayout {
            spacing: 10
            Heading { text: "连接参数" }
            GridLayout {
              Layout.fillWidth: true
              columns: 2
              columnSpacing: 12
              rowSpacing: 8
              Caption { text: "MQTT 服务器" }
              SettingField {
                id: host
                objectName: "mqttHost"
                fieldKey: "mqtt.host"
                Accessible.name: "MQTT 主机名或 IP"
                text: root.form.host || ""
              }
              Caption { text: "MQTT 端口" }
              SettingField {
                id: port
                objectName: "mqttPort"
                fieldKey: "mqtt.port"
                Accessible.name: "MQTT 端口"
                text: root.form.port || ""
              }
              Caption { text: "连接超时（毫秒）" }
              SettingField {
                id: timeout
                objectName: "mqttTimeoutMs"
                fieldKey: "mqtt.connectTimeoutMs"
                Accessible.name: "连接超时（毫秒）"
                text: root.form.timeoutMs || ""
              }
              Caption { text: "UDP 本机地址" }
              SettingField {
                id: address
                objectName: "videoAddress"
                fieldKey: "video.bindAddress"
                Accessible.name: "UDP 本机 IPv4 地址"
                text: root.form.bindAddress || ""
              }
              Caption { text: "UDP 监听端口" }
              SettingField {
                id: videoPort
                objectName: "videoPort"
                fieldKey: "video.port"
                Accessible.name: "UDP 监听端口"
                text: root.form.videoPort || ""
              }
            }
            GlassCheck {
              id: videoSwitch
              objectName: "videoEnabled"
              text: root.form.optionalVideo ? "接收主图传" : "步兵始终接收主图传"
              enabled: !!root.form.optionalVideo
              checked: !!root.form.videoEnabled
            }
            Item { Layout.fillHeight: true }
          }
        }
        Section {
          Layout.preferredWidth: 377
          contentItem: ColumnLayout {
            spacing: 10
            Heading { text: "访问范围" }
            Caption {
              Layout.fillWidth: true
              text: root.choice.readOnly ? "只读辅助屏。赛事操作请在官方端完成。"
                    : "只勾选本席已获授权的操作。未登记时仅接收数据，本机登记不能替代官方授权。"
              color: root.choice.readOnly ? Theme.aqua : Theme.muted
              font.pixelSize: 14
              lineHeight: 1.26
              wrapMode: Text.Wrap
            }
            GridLayout {
              Layout.fillWidth: true
              columns: 2
              columnSpacing: 8
              rowSpacing: 3
              Repeater {
                id: permissions
                model: root.choice.permissions || []
                delegate: GlassCheck {
                  required property var modelData
                  objectName: "grant_" + modelData.key
                  Layout.fillWidth: true
                  Layout.preferredWidth: 150
                  Layout.minimumWidth: 0
                  text: modelData.title
                  checked: modelData.configured
                }
              }
            }
            Item { Layout.fillHeight: true }
          }
        }
      }
      Label {
        Layout.fillWidth: true
        objectName: "settingsError"
        Accessible.id: objectName
        visible: text.length > 0
        text: root.resetPending ? "恢复默认将替换此环境和编号的本机设置，并清空已登记的许可。请再次确认。"
          : root.pending ? "请确认已获授权  ·  " + (root.choice.simulation ? "模拟" : "正式") + "  ·  "
            + root.choice.summary + "\n" + root.pending.titles : root.error
        textFormat: Text.PlainText
        color: Theme.amber
        wrapMode: Text.WrapAnywhere
      }
      RowLayout {
        Layout.fillWidth: true
        spacing: 12
        GlassButton {
          objectName: "resetConnectionSettings"
          text: root.resetPending ? "确认恢复默认" : "恢复默认"
          implicitWidth: 130
          enabled: !root.pending
          onClicked: root.restoreDefaults()
        }
        Item { Layout.fillWidth: true }
        GlassButton {
          objectName: "cancelConnectionSettings"
          text: root.editing ? "取消" : "返回修改"
          implicitWidth: 112
          onClicked: root.back()
        }
        GlassButton {
          objectName: "saveConnectionSettings"
          text: root.pending ? "已核实，确认保存" : "保存并返回"
          implicitWidth: 174
          highlighted: true
          enabled: !!root.choice.ready && !root.resetPending
          onClicked: root.save()
        }
      }
    }
  }
}
