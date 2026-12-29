import QtQuick
import RM27.Client 1.0

// 仅保存操作手本次核实的草稿。选择、时刻或现场条件变化时由表单撤销。
QtObject {
  id: root
  required property ClientViewModel viewModel
  required property string action
  readonly property string previousId: viewModel.commandStates.assembly?.requestId ?? "0"
  readonly property string context: viewModel.draftContext
  property var review: null
  property string refusal: ""
  readonly property bool ready: review !== null
  onContextChanged: clear()
  onPreviousIdChanged: clear()
  onActionChanged: clear()

  function clear() {
    review = null
    refusal = ""
  }

  function verify(level, verified, pair = false, timeMs = "") {
    clear()
    if (!level || !verified)
      return
    const draft = { context, previous: previousId, action, level, verified, pair, timeMs }
    refusal = viewModel.checkAssemblyOrder(draft.context, draft.previous, draft.action, draft.level,
                                           draft.verified, draft.pair, draft.timeMs)
    if (!refusal)
      review = draft
  }

  function submit() {
    const draft = review
    if (!draft)
      return
    clear()
    refusal = viewModel.submitAssemblyOrder(draft.context, draft.previous, draft.action, draft.level,
                                            draft.verified, draft.pair, draft.timeMs)
  }
}
