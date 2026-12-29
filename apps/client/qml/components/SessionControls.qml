import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property bool showBusinessAction
  required property bool editingMark
  property bool controllerForwarding: false
  signal toggleMark()
  signal showBuffs()

  spacing: 16

  function connectionHint()
  {
    if (viewModel.preview) {
      return "内置心跳仅用于界面预览。"
    }
    if (!viewModel.commanderSeat) {
      return "订阅就绪后仍需等待数据。请留意各项接收状态。"
    }
    return viewModel.videoReception
      ? "指挥席按空中编号接入。请在现场确认收到的图源和朝向。"
      : "指挥席按空中编号接入。当前配置未启用主图传。"
  }

  // 按钮和快捷键都由会话复核席位与权限。工作台隐藏时不接收 F6。
  Shortcut {
    sequence: "F6"
    context: Qt.WindowShortcut
    enabled: root.visible && root.showBusinessAction
    autoRepeat: false
    onActivated: root.viewModel.requestBusinessAction()
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 12
    Button {
      objectName: "startButton"
      text: "启动数据源"
      enabled: root.viewModel.canStart
      onClicked: root.viewModel.start()
    }
    Button {
      objectName: "stopButton"
      text: "停止"
      enabled: root.viewModel.active
      onClicked: root.viewModel.stop()
    }
    Button {
      objectName: "competitionActionButton"
      text: "查看许可 (F6)"
      visible: root.showBusinessAction
      onClicked: root.viewModel.requestBusinessAction()
    }
    Button {
      objectName: "markDraftButton"
      Accessible.id: objectName
      visible: root.viewModel.commanderSeat
      enabled: root.viewModel.draftContext.length > 0
      text: root.editingMark ? "收起并清空标记" : "标记草稿"
      onClicked: root.toggleMark()
    }
    Button {
      objectName: "buffDetailsButton"
      Accessible.id: objectName
      text: "查看增益"
      visible: root.viewModel.infantrySeat
      onClicked: root.showBuffs()
    }
    Label {
      objectName: "heavyControlLabel"
      Accessible.id: objectName
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      visible: root.viewModel.heavySeat
      text: root.controllerForwarding ? "重装控制 · 控制器转发已启用，手动输入已锁定"
                                      : "重装控制 · " + root.viewModel.heavyControlText
      color: "#29486b"
      wrapMode: Text.Wrap
    }
    Label {
      Layout.fillWidth: true
      visible: !root.viewModel.infantrySeat && !root.viewModel.heavySeat
      text: root.connectionHint()
      color: "#526078"
      wrapMode: Text.Wrap
    }
    Label {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      visible: root.viewModel.infantrySeat
      objectName: "customByteSummary"
      Accessible.id: objectName
      text: "自定义下行 · " + root.viewModel.customByteSummary
      textFormat: Text.PlainText
      color: "#334155"
      font.weight: Font.DemiBold
      horizontalAlignment: Text.AlignRight
      wrapMode: Text.Wrap
    }
  }

  ColumnLayout {
    id: manual
    Layout.fillWidth: true
    visible: !root.controllerForwarding && root.viewModel.canSendHeavyControl
             && root.viewModel.draftContext.length > 0
    property string context: ""
    property string feedback: ""

    function clearInput()
    {
      context = ""
      bytes.clear()
      feedback = ""
    }

    onVisibleChanged: if (!visible) clearInput()
    Connections {
      target: root.viewModel
      function onDraftContextChanged() { manual.clearInput() }
    }

    RowLayout {
      Layout.fillWidth: true
      TextField {
        id: bytes
        objectName: "heavyControlBytes"
        Accessible.id: objectName
        Accessible.name: "重装控制字节"
        Layout.fillWidth: true
        placeholderText: "十六进制原字节，留空表示显式空块"
        onTextChanged: {
          manual.context = ""
          manual.feedback = ""
        }
      }
      Button {
        objectName: "inspectHeavyBytes"
        Accessible.id: objectName
        text: "核对字节"
        onClicked: {
          const result = root.viewModel.inspectHeavyControl(bytes.text)
          manual.context = result.ok ? root.viewModel.draftContext : ""
          manual.feedback = result.detail
        }
      }
      Button {
        objectName: "sendHeavyBytes"
        Accessible.id: objectName
        text: "确认发送一次"
        enabled: manual.context.length > 0 && manual.context === root.viewModel.draftContext
        onClicked: {
          const context = manual.context
          const payload = bytes.text
          manual.clearInput()
          manual.feedback = root.viewModel.sendHeavyControlOnce(context, payload)
        }
      }
    }

    Label {
      objectName: "heavyControlResult"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      text: manual.feedback || "手动联调仅供已确认格式的样本使用。不会自动发送或重试。"
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }
  }

  Label {
    Layout.fillWidth: true
    objectName: "actionFeedbackLabel"
    text: root.viewModel.actionFeedback
    visible: root.showBusinessAction && text.length > 0
    wrapMode: Text.Wrap
  }
}
