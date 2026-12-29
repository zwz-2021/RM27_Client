import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.dartReading
  readonly property string accessError: viewModel.sessionReading.dartErrors?.dartLaunch ?? "请等待本局身份。"
  readonly property string previousId: viewModel.commandStates.dartLaunch?.requestId ?? "0"
  readonly property bool available: !accessError && reading.reviewLaunch === true && !!reading.targetId
  readonly property var elapsed: viewModel.gameReading.stageElapsedSec
  readonly property string terms: [viewModel.draftContext, previousId, reading.targetId,
                                    reading.gateCode, available, accessError].join("|")
  readonly property string blocker: {
    if (!available)
      return accessError || viewModel.dartLimitsText || "请等待有效目标和完全开启的闸门。"
    if (elapsed === undefined)
      return "请等待比赛已过秒数。"
    if (!opened.text || !stock.text)
      return "请向官方端核实本次完全开启时刻和余镖。"
    return viewModel.reviewDartLaunch(reading.targetId, opened.text, stock.text)
  }

  property var review: null
  property string refusal: ""
  signal submitted()
  signal back()
  spacing: 9

  function invalidate() {
    if (verification)
      verification.checked = false
    review = null
    refusal = ""
  }

  function clear() {
    invalidate()
    opened.clear()
    stock.clear()
  }

  // 核实时冻结局次、前次请求和现场值。提交前先撤销核实，失败也不能复用。
  function submit() {
    if (!review || blocker || !verification.checked)
      return
    const order = review
    clear()
    const error = viewModel.confirmDartLaunch(order.context, order.previousId, order.target,
                                              order.opened, order.stock, true)
    if (error)
      refusal = "本次未发送  ·  " + error
    else
      submitted()
  }

  onTermsChanged: if (opened && stock) clear()
  onBlockerChanged: if (blocker && review) invalidate()

  TaskText {
    text: root.refusal || root.blocker || "仅确认发射一枚，实际出镖须另核。"
    color: root.refusal || !root.available || (root.blocker && opened.text && stock.text)
           ? Theme.amber : Theme.muted
    font.pixelSize: 14
  }
  ColumnLayout {
    Layout.fillWidth: true
    visible: root.available
    spacing: 8
    TaskValue { caption: "比赛已过"; value: (root.elapsed ?? "—") + " 秒" }
    TaskText { text: "完全开闸时  ·  比赛已过秒数"; color: Theme.muted; font.pixelSize: 14 }
    GlassField {
      id: opened
      objectName: "dartOpenedSeconds"
      Accessible.name: "完全开启时比赛已过秒数"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      placeholderText: "填官方记录，勿填倒计时"
      inputMethodHints: Qt.ImhDigitsOnly
      onTextChanged: root.invalidate()
    }
    TaskText { text: "官方端核实的实际余镖（枚）"; color: Theme.muted; font.pixelSize: 14 }
    GlassField {
      id: stock
      objectName: "dartRemainingStock"
      Accessible.name: "实际剩余飞镖枚数"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      placeholderText: "实际余镖"
      inputMethodHints: Qt.ImhDigitsOnly
      onTextChanged: root.invalidate()
    }
    GlassCheck {
      id: verification
      objectName: "reviewDartLaunch"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      text: "已核实本次发射窗和余镖"
      enabled: !root.blocker
      onClicked: root.review = checked ? {
        context: root.viewModel.draftContext, previousId: root.previousId,
        target: root.reading.targetId, opened: opened.text, stock: stock.text
      } : null
    }
    GlassButton {
      objectName: "confirmDartLaunch"
      Layout.fillWidth: true
      enabled: !!root.review && !root.blocker && verification.checked
      highlighted: true
      text: (root.width < 221 ? "单发 · " : "确认单发 · ") + (root.reading.target ?? "—")
      onClicked: root.submit()
    }
  }
  GlassButton {
    objectName: "backFromDartLaunch"
    Layout.fillWidth: true
    text: root.available ? "放弃并返回" : "返回飞镖"
    onClicked: root.back()
  }
}
