import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property string accessError
  readonly property bool popupOpen: scope.popup.visible || style.popup.visible || target.popup.visible
                                   || glyph.popup.visible
  readonly property bool picking: target.currentIndex === 0
  readonly property var point: picking ? viewModel.mapTargetMarker(xInput.text, yInput.text).point ?? null : null
  readonly property int scopeCode: scope.currentIndex
  readonly property bool designated: scopeCode === 0
  property var receiverIds: []
  readonly property string receivers: designated ? receiverIds.join(",") : ""
  readonly property int kindCode: style.currentIndex + 1
  readonly property bool custom: kindCode === 4
  readonly property string icon: custom ? glyph.currentValue ?? "" : ""
  readonly property int targetCode: target.currentIndex + 1
  readonly property bool byNumber: targetCode === 2
  property int opponentId: 0
  readonly property string opponent: byNumber && opponentId ? String(opponentId) : ""
  readonly property string targetHint: !byNumber ? "请先选择目标"
                                      : opponent ? "未发送   对方 ID " + opponent : "请选择对方编号"
  // 只保存打开本次表单的代次。失焦或换局时，即使界面尚在收起也不能借用新代次。
  property string context: ""
  Component.onCompleted: context = viewModel.draftContext
  readonly property bool current: !!context && context === viewModel.draftContext
  readonly property var review: reviewInput()
  readonly property string hint: scopeCode < 0 ? "请选择接收范围。"
                                 : designated && !receivers ? "请选择己方接收编号。"
                                 : !kindCode ? "请选择标记类型。"
                                 : custom && !icon ? "请选择图标字母。"
                                 : !targetCode ? "请选择标记目标。"
                                 : byNumber && !opponent ? "请选择对方地面机器人编号。"
                                 : picking && !xInput.text && !yInput.text ? "点图选择坐标，或直接填写米值。"
                                 : review.error
  readonly property bool ready: current && !!review.parameters && !accessError && !hint
                                && !popupOpen && !sending && (!refusal || rechecked)
  property bool rechecked: false
  property bool sending: false
  property string refusal: ""
  signal abandon()
  signal submitted()
  spacing: 8
  onReviewChanged: {
    refusal = ""
    rechecked = false
  }

  function reviewInput() {
    return viewModel.reviewMapDraft(context, scopeCode, receivers, kindCode, icon,
                                    targetCode, xInput.text, yInput.text, opponent)
  }

  function recheck() {
    if (!current || accessError || sending)
      return
    const result = reviewInput()
    rechecked = !!result.parameters
    if (!rechecked)
      refusal = result.error
  }

  component RobotOptions: RowLayout {
    id: options
    required property var choices
    required property var selectedIds
    required property string prefix
    required property string label
    signal chosen(int robotId)
    Layout.fillWidth: true
    spacing: 8
    Repeater {
      model: options.choices
      delegate: GlassButton {
        required property int modelData
        objectName: options.prefix + modelData
        Accessible.name: options.label + " " + text + (selected ? " 已选" : "")
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        Layout.minimumWidth: 0
        text: String(modelData)
        selected: options.selectedIds.includes(modelData)
        onClicked: options.chosen(modelData)
      }
    }
  }

  function toggleReceiver(id) {
    // 保留操作手的选择次序。补零、阵营及投递资格都交给原来的会话校验。
    receiverIds = receiverIds.includes(id) ? receiverIds.filter(value => value !== id)
                                          : receiverIds.concat([id])
  }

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
    rechecked = false
    refusal = viewModel.sendMapClick(context, scopeCode, receivers, kindCode, icon,
                                     targetCode, xInput.text, yInput.text, opponent)
    // 到达传输层时若有新状态待处理，保留原草稿并要求重新核对，不自动重试。
    if (refusal) {
      sending = false
      return
    }
    submitted()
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
      model: ["指定己方编号", "广播不含哨兵", "广播含哨兵"]
      onActivated: if (!root.designated) root.receiverIds = []
    }
    RobotOptions {
      visible: root.designated
      Layout.columnSpan: 2
      choices: root.viewModel.draftField.recipients ?? []
      selectedIds: root.receiverIds
      prefix: "markReceiver"
      label: "己方接收编号"
      onChosen: id => root.toggleReceiver(id)
    }
    TaskText { text: "类型"; Layout.fillWidth: false; color: Theme.muted }
    GlassChoice {
      id: style
      objectName: "markerKind"
      Accessible.name: "标记类型"
      model: ["攻击", "防御", "警戒", "自定义"]
      onActivated: if (!root.custom) glyph.currentIndex = -1
    }
    TaskText { text: "图标"; visible: root.custom; Layout.fillWidth: false; color: Theme.muted }
    GlassChoice {
      id: glyph
      visible: root.custom
      objectName: "markerGlyph"
      Accessible.name: "自定义图标"
      model: root.viewModel.draftField.icons ?? []
      textRole: "label"
      valueRole: "glyph"
      popup.height: Math.min(glyph.count * 40, 240)
    }
    TaskText { text: "目标"; Layout.fillWidth: false; color: Theme.muted }
    GlassChoice {
      id: target
      objectName: "markerTarget"
      Accessible.name: "标记目标"
      model: ["地图坐标", "对方编号"]
      onActivated: {
        if (root.picking) {
          root.opponentId = 0
        } else {
          xInput.clear()
          yInput.clear()
        }
      }
    }
  }
  RobotOptions {
    visible: root.byNumber
    choices: root.viewModel.draftField.opponents ?? []
    selectedIds: [root.opponentId]
    prefix: "markOpponent"
    label: "对方目标编号"
    onChosen: id => root.opponentId = id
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
    visible: !root.designated
    text: root.byNumber ? "编号目标没有坐标，不在图上落点。" : "白虚线为草稿，金色为实收。"
    font.pixelSize: 14
    color: Theme.muted
  }
  TaskText {
    objectName: "markerReview"
    text: root.accessError || root.hint || root.review.parameters?.summary || root.review.text
    color: root.accessError || (!!root.review.error && root.picking && !!xInput.text)
           ? Theme.amber : Theme.white
  }
  TaskText {
    objectName: "markerBytes"
    visible: !!root.review.parameters?.recipientHex
    text: "字节   " + (root.review.parameters?.recipientHex ?? "")
    color: Theme.muted
    font.pixelSize: 14
  }
  TaskText {
    objectName: "markerRefusal"
    visible: !!root.refusal
    text: "上次未发送  ·  " + root.refusal
    color: Theme.amber
    font.pixelSize: 14
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 9
    GlassButton {
      objectName: "cancelMark"
      visible: !root.refusal
      text: "放弃草稿"
      onClicked: root.abandon()
    }
    GlassButton {
      // 重核始终在左侧，完成后仍占原位，连续点击不能落到右侧发布键。
      objectName: "recheckMark"
      visible: !!root.refusal
      enabled: root.current && !root.accessError && !root.rechecked
      text: root.rechecked ? "已重核" : "重新核对"
      onClicked: root.recheck()
    }
    GlassButton {
      objectName: "publishMark"
      Layout.fillWidth: true
      text: root.icon ? "发布 " + root.icon + " 标记"
                      : style.currentText ? "发布" + style.currentText + "标记" : "发布标记"
      enabled: root.ready
      highlighted: true
      onClicked: root.publish()
    }
  }
  GlassButton {
    objectName: "abandonRefusedMark"
    visible: !!root.refusal
    Layout.fillWidth: true
    text: "放弃草稿  Esc"
    onClicked: root.abandon()
  }
}
