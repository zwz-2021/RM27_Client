import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property string accessError
  readonly property bool popupOpen: scope.popup.visible || style.popup.visible || target.popup.visible
  readonly property bool picking: target.currentIndex === 0
  readonly property var point: picking ? viewModel.mapTargetMarker(xInput.text, yInput.text).point ?? null : null
  readonly property int scopeCode: scope.currentIndex < 0 ? -1 : scope.currentIndex + 1
  readonly property int kindCode: style.currentIndex + 1
  readonly property int targetCode: target.currentIndex + 1
  readonly property var review: viewModel.reviewMapDraft(viewModel.draftContext, scopeCode, "",
                                                         kindCode, "", targetCode, xInput.text, yInput.text, "")
  readonly property string hint: scopeCode < 0 ? "请选择接收范围。"
                                 : !kindCode ? "请选择标记类型。"
                                 : !targetCode ? "请选择标记目标。"
                                 : picking && !xInput.text && !yInput.text ? "点图选择坐标，或直接填写米值。"
                                 : review.error
  readonly property bool ready: !accessError && !hint && !popupOpen && !sending && !refusal
  property bool sending: false
  property string refusal: ""
  signal abandon()
  signal submitted(string summary)
  spacing: 10
  onReviewChanged: refusal = ""

  function pick(metres) {
    if (!picking || popupOpen)
      return
    // 场地反算已包含阵营变换。输入框和待发送坐标始终使用同一组米值。
    xInput.text = metres == null ? "" : String(Number(metres.x.toFixed(4)))
    yInput.text = metres == null ? "" : String(Number(metres.y.toFixed(4)))
  }

  function publish() {
    if (!ready)
      return
    sending = true
    const summary = scope.currentText + " · " + style.currentText + "\n" + xInput.text + ", " + yInput.text + " m"
    refusal = viewModel.sendMapClick(viewModel.draftContext, scopeCode, "", kindCode, "",
                                     targetCode, xInput.text, yInput.text, "")
    // 到达传输层时若有新状态待处理，保留原草稿并要求重新核对，不自动重试。
    if (refusal) {
      sending = false
      return
    }
    submitted(summary)
  }

  TaskValue { caption: "标记草稿"; value: "未发送"; ink: Theme.aqua }
  GridLayout {
    Layout.fillWidth: true
    columns: 2
    rowSpacing: 9
    columnSpacing: 10
    TaskText { text: "范围"; Layout.fillWidth: false; color: Theme.muted }
    GlassChoice {
      id: scope
      objectName: "markerScope"
      Accessible.name: "接收范围"
      model: ["广播不含哨兵", "广播含哨兵"]
    }
    TaskText { text: "类型"; Layout.fillWidth: false; color: Theme.muted }
    GlassChoice {
      id: style
      objectName: "markerKind"
      Accessible.name: "标记类型"
      model: ["攻击", "防御", "警戒"]
    }
    TaskText { text: "目标"; Layout.fillWidth: false; color: Theme.muted }
    GlassChoice {
      id: target
      objectName: "markerTarget"
      Accessible.name: "标记目标"
      model: ["地图坐标"]
    }
  }
  RowLayout {
    visible: root.picking
    Layout.fillWidth: true
    spacing: 8
    GlassField {
      id: xInput
      objectName: "markerX"
      Accessible.name: "场地 X 米"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      placeholderText: "X  米"
    }
    GlassField {
      id: yInput
      objectName: "markerY"
      Accessible.name: "场地 Y 米"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      placeholderText: "Y  米"
    }
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  TaskText {
    text: "白虚线为草稿，金色为实收。"
    font.pixelSize: 14
    color: Theme.muted
  }
  TaskText {
    objectName: "markerReview"
    text: root.accessError || root.hint || root.review.text
    color: root.accessError || (!!root.review.error && root.picking && !!xInput.text)
           ? Theme.amber : Theme.white
  }
  TaskText {
    objectName: "markerRefusal"
    visible: !!root.refusal
    text: "本次未发送  ·  " + root.refusal
    color: Theme.amber
    font.pixelSize: 14
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 9
    GlassButton {
      objectName: "cancelMark"
      text: "放弃草稿"
      onClicked: root.abandon()
    }
    GlassButton {
      objectName: "recheckMark"
      visible: !!root.refusal
      Layout.fillWidth: true
      text: "重新核对"
      onClicked: root.refusal = ""
    }
    GlassButton {
      objectName: "publishMark"
      visible: !root.refusal
      Layout.fillWidth: true
      text: style.currentText ? "发布" + style.currentText + "标记" : "发布标记"
      enabled: root.ready
      highlighted: true
      onClicked: root.publish()
    }
  }
}
