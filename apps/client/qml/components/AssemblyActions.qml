pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
  readonly property var core: viewModel.techCoreReading
  readonly property var command: viewModel.commandStates.assembly
  readonly property string previousId: command?.requestId ?? "0"
  readonly property string accessError: viewModel.draftContext
                                        ? viewModel.operationAccessError("assembly") : "等待本席身份"
  readonly property bool fixedLevel: action !== "start" && !!command?.difficulty
  readonly property var choices: [
    { key: "start", label: "开始装配", note: "核实装配区增益点已激活，对方装配状态允许选择此档。" },
    { key: "confirm", label: "确认装配", note: "核实本次难度、所需步骤和检卡状态。三级起核对两轴旋转。确认后不得继续干预单元。" },
    { key: "cancel", label: "取消装配", note: "核实本次难度、仍需取消且允许回收。战亡后须在 15 秒内撤离，按实际战亡时刻核对。" }
  ]
  property var selection: null
  readonly property string action: selection?.key ?? ""
  property int difficulty: 0
  property var review: null
  property string refusal: ""
  padding: 12
  background: Rectangle {
    color: "#ffffff"
    border.color: "#cddbeb"
    radius: 8
  }

  function clearReview()
  {
    review = null
    refusal = ""
  }

  function selectOperation(choice)
  {
    clearReview()
    selection = choice
    difficulty = choice && fixedLevel ? command.difficulty : 0
    timeField.clear()
    pairCheck.checked = false
  }

  function verify()
  {
    clearReview()
    const draft = { context: viewModel.draftContext, previous: previousId, action: action,
                    level: difficulty, pair: pairCheck.checked, time: timeField.text }
    refusal = viewModel.checkAssemblyOrder(draft.context, draft.previous, draft.action, draft.level,
                                           true, draft.pair, draft.time)
    if (!refusal) review = draft
  }

  function send()
  {
    const draft = review
    clearReview()
    if (!draft) return
    refusal = viewModel.submitAssemblyOrder(draft.context, draft.previous, draft.action, draft.level,
                                            true, draft.pair, draft.time)
    if (!refusal) selectOperation(null)
  }

  onVisibleChanged: if (!visible && selection) selectOperation(null)
  onPreviousIdChanged: if (selection) selectOperation(null)
  Connections {
    target: root.viewModel
    function onDraftContextChanged()
    {
      if (root.selection) root.selectOperation(null)
    }
  }

  component Note: Label {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Accessible.id: objectName
    Accessible.name: text
    color: "#304d70"
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
  }

  ColumnLayout {
    anchors.fill: parent
    spacing: 7
    Note {
      font.bold: true
      font.pixelSize: 16
      text: "重装装配    " + (root.core.position ?? "—") + "    可选上限 " + (root.core.difficulty ?? "—")
    }
    Note {
      objectName: "assemblyActionStatus"
      visible: text.length > 0
      text: root.refusal || root.accessError || (root.command
            ? root.command.operationText + " · " + root.command.difficulty + " 级 · " + root.command.text : "")
      color: root.refusal || root.accessError ? "#91400b" : "#153f6b"
    }
    Flow {
      Layout.fillWidth: true
      visible: !root.accessError
      spacing: 6
      Repeater {
        model: root.choices
        Button {
          required property var modelData
          objectName: "assemblyAction_" + modelData.key
          Accessible.id: objectName
          text: modelData.label
          highlighted: root.action === modelData.key
          onClicked: root.selectOperation(highlighted ? null : modelData)
        }
      }
      Repeater {
        model: root.selection ? 4 : 0
        Button {
          required property int index
          objectName: "assemblyLevel" + (index + 1)
          Accessible.id: objectName
          text: (index + 1) + " 级"
          highlighted: root.difficulty === index + 1
          enabled: !root.fixedLevel
          onClicked: {
            root.difficulty = index + 1
            pairCheck.checked = false
            root.clearReview()
          }
        }
      }
    }
    Note {
      visible: !!root.selection
      text: (root.selection?.note ?? "") + (root.action === "confirm" || root.action === "cancel"
            ? " 中途接入时请按现场实际难度选档。" : "")
    }
    CheckBox {
      id: pairCheck
      objectName: "assemblyCooperation"
      Accessible.id: objectName
      visible: root.action === "confirm" && root.difficulty === 4
      text: "已核实双核心 45 秒总窗和步骤 2、3、5、6 各自 5 秒间隔"
      onToggled: root.clearReview()
    }
    Flow {
      Layout.fillWidth: true
      visible: !!root.selection
      spacing: 6
      TextField {
        id: timeField
        objectName: "assemblyEventTime"
        Accessible.id: objectName
        Accessible.name: placeholderText
        width: 318
        visible: root.action !== "start"
        placeholderText: root.action === "confirm" ? "仅重试填确认失败时的比赛已用毫秒"
                                                   : "仅战亡填战亡时的比赛已用毫秒"
        inputMethodHints: Qt.ImhDigitsOnly
        validator: RegularExpressionValidator { regularExpression: /[0-9]*/ }
        onTextChanged: root.clearReview()
      }
      Button {
        objectName: "reviewAssembly"
        Accessible.id: objectName
        text: "已核实现场，检查条件"
        enabled: root.difficulty > 0
        onClicked: root.verify()
      }
      Button {
        objectName: "submitAssembly"
        Accessible.id: objectName
        enabled: !!root.review
        highlighted: enabled
        text: root.review ? "确认发送 · " + root.selection.label + " · " + root.review.level + " 级" : "确认发送"
        onClicked: root.send()
      }
    }
  }
}
