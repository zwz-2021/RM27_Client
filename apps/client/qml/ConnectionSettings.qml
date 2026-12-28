import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
  id: root
  required property QtObject picker
  property var choice: ({})
  readonly property var form: choice.form || ({})
  property string error: ""
  property bool resetPending: false
  property var pending: null
  readonly property bool editing: !resetPending && !pending
  signal finished()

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
    if (!error)
      finished()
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

  component SettingField: TextField {
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 60
    Layout.preferredWidth: 100
    implicitHeight: 38
    selectByMouse: true
  }

  contentWidth: availableWidth
  contentHeight: body.implicitHeight + 48
  clip: true
  ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
  ColumnLayout {
    id: body
    width: Math.min(700, root.availableWidth - 48)
    x: (root.availableWidth - width) / 2
    y: 24
    spacing: 16
    Label {
      text: "高级设置"
      font.pixelSize: 24
      font.bold: true
    }
    Label {
      Layout.fillWidth: true
      objectName: "settingsIdentity"
      Accessible.id: objectName
      text: (root.choice.simulation ? "模拟" : "正式") + "    /    " + (root.choice.summary || "")
      color: "#334561"
      font.bold: true
      wrapMode: Text.Wrap
    }
    GridLayout {
      Layout.fillWidth: true
      columns: 4
      columnSpacing: 12
      rowSpacing: 12
      visible: !!root.choice.ready
      enabled: root.editing
      Label { text: "MQTT 服务器" }
      SettingField {
        id: host
        objectName: "mqttHost"
        Accessible.name: "MQTT 主机名或 IP"
        text: root.form.host || ""
      }
      Label { text: "端口" }
      SettingField {
        id: port
        objectName: "mqttPort"
        Accessible.name: "MQTT 端口"
        Layout.maximumWidth: 100
        text: root.form.port || ""
      }
      Label { text: "连接超时（毫秒）" }
      SettingField {
        id: timeout
        objectName: "mqttTimeoutMs"
        Accessible.name: "连接超时（毫秒）"
        text: root.form.timeoutMs || ""
      }
      Item { Layout.columnSpan: 2 }
      Label { text: "UDP 本机地址" }
      SettingField {
        id: address
        objectName: "videoAddress"
        Accessible.name: "UDP 本机 IPv4 地址"
        text: root.form.bindAddress || ""
      }
      Label { text: "端口" }
      SettingField {
        id: videoPort
        objectName: "videoPort"
        Accessible.name: "UDP 监听端口"
        Layout.maximumWidth: 100
        text: root.form.videoPort || ""
      }
      CheckBox {
        id: videoSwitch
        objectName: "videoEnabled"
        Accessible.id: objectName
        Layout.columnSpan: 4
        text: root.form.optionalVideo ? "接收主图传" : "步兵始终接收主图传"
        enabled: !!root.form.optionalVideo
        checked: !!root.form.videoEnabled
      }
    }
    ColumnLayout {
      Layout.fillWidth: true
      visible: permissions.count > 0
      enabled: root.editing
      spacing: 6
      Label { text: "本机操作许可"; font.bold: true }
      Label {
        Layout.fillWidth: true
        text: "只勾选已经获准的操作。全部取消后只接收数据，本机登记不能替代官方授权。"
        wrapMode: Text.Wrap
        font.pixelSize: 14
        color: "#53647e"
      }
      GridLayout {
        Layout.fillWidth: true
        columns: root.availableWidth >= 690 ? 3 : 2
        columnSpacing: 8
        rowSpacing: 4
        Repeater {
          id: permissions
          model: root.choice.permissions || []
          delegate: CheckBox {
            required property var modelData
            objectName: "grant_" + modelData.key
            Accessible.id: objectName
            Layout.fillWidth: true
            text: modelData.title
            checked: modelData.configured
          }
        }
      }
    }
    Label {
      Layout.fillWidth: true
      text: "只保存到本机的当前环境和编号。程序不会更改系统网卡。"
      color: "#53647e"
      wrapMode: Text.Wrap
      font.pixelSize: 14
    }
    Label {
      Layout.fillWidth: true
      objectName: "settingsError"
      Accessible.id: objectName
      visible: text.length > 0
      text: root.resetPending ? "恢复默认将替换这台设备的本机设置，并清空已登记的许可。请再次确认。"
        : root.pending ? "请确认已获授权  ·  " + (root.choice.simulation ? "模拟" : "正式") + "  ·  "
          + root.choice.summary + "\n" + root.pending.titles : root.error
      textFormat: Text.PlainText
      color: "#b42318"
      wrapMode: Text.WrapAnywhere
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: 12
      Button {
        objectName: "resetConnectionSettings"
        Accessible.id: objectName
        text: root.resetPending ? "确认恢复默认" : "恢复默认"
        enabled: !root.pending
        onClicked: root.restoreDefaults()
      }
      Item { Layout.fillWidth: true }
      Button {
        objectName: "cancelConnectionSettings"
        Accessible.id: objectName
        text: root.pending ? "返回修改" : "取消"
        onClicked: {
          if (root.pending)
            root.pending = null
          else if (root.resetPending)
            root.resetPending = false
          else
            root.finished()
        }
      }
      Button {
        objectName: "saveConnectionSettings"
        Accessible.id: objectName
        text: root.pending ? "已核实，确认保存" : "保存并返回"
        highlighted: true
        enabled: !!root.choice.ready && !root.resetPending
        onClicked: root.save()
      }
    }
  }
}
