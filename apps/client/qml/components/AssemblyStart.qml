pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var core: viewModel.techCoreReading
  readonly property var command: viewModel.commandStates.assembly
  readonly property string previousId: command?.requestId ?? "0"
  readonly property var blocks: core.selectionBlocks ?? []
  readonly property string selectionStatus: blocks[level - 1] ?? ""
  property int level: 0
  property var review: null
  property string refusal: ""
  Layout.fillWidth: true
  spacing: 8

  function reset(nextLevel) {
    review = null
    refusal = ""
    level = nextLevel
    verified.checked = false
  }

  function reviewStart() {
    review = null
    refusal = ""
    if (!verified.checked || !level)
      return
    const draft = { context: viewModel.draftContext, previous: previousId, level: level }
    refusal = viewModel.checkAssemblyOrder(draft.context, draft.previous, "start", draft.level,
                                           verified.checked, false, "")
    if (!refusal)
      review = draft
    else
      verified.checked = false
  }

  function submit() {
    const draft = review
    if (!draft || !verified.checked)
      return
    reset(0)
    refusal = viewModel.submitAssemblyOrder(draft.context, draft.previous, "start", draft.level,
                                            true, false, "")
  }

  // 同一限制合并级别。限制说明仅用于展示，不能反向解析为权限。
  function describeRestrictions() {
    const reasons = new Map()
    for (let i = 0; i < blocks.length; ++i) {
      const block = blocks[i]
      if (!block)
        continue
      if (!reasons.has(block))
        reasons.set(block, [])
      reasons.get(block).push(i + 1)
    }
    const lines = []
    reasons.forEach((levels, block) => lines.push(levels.join("、") + " 级  " + block))
    return lines.join("\n")
  }

  onSelectionStatusChanged: if (level && selectionStatus) reset(0)
  onPreviousIdChanged: if (level) reset(0)
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.reset(0) }
  }
  TaskText {
    text: "选择本次难度"
    font.bold: true
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 8
    Repeater {
      model: 4
      GlassButton {
        required property int index
        objectName: "startLevel" + (index + 1)
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        text: (index + 1) + " 级"
        selected: root.level === index + 1
        enabled: root.blocks[index] === ""
        Accessible.description: root.blocks[index] || "选择后仍需核实现场条件"
        onClicked: root.reset(selected ? 0 : index + 1)
      }
    }
  }
  TaskText {
    text: root.describeRestrictions()
    color: Theme.muted
    font.pixelSize: 14
    visible: text.length > 0
  }
  GlassCheck {
    id: verified
    objectName: "verifyStart"
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    enabled: root.level > 0
    text: "已核实装配区激活且对方状态允许"
    onToggled: root.reviewStart()
  }
  TaskText {
    text: root.refusal
    color: Theme.amber
    visible: text.length > 0
  }
  GlassButton {
    objectName: "beginAssembly"
    Layout.fillWidth: true
    enabled: root.review != null && verified.checked
    highlighted: enabled
    text: root.level ? "开始装配  ·  " + root.level + " 级" : "请先选择难度"
    onClicked: root.submit()
  }
}
