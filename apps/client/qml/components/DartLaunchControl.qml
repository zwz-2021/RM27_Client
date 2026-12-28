import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.dartReading
  readonly property var lastLaunch: viewModel.commandStates.dartLaunch
  readonly property string lastId: lastLaunch?.requestId ?? "0"
  readonly property int targetId: reading.targetId ?? 0
  readonly property string accessError: viewModel.draftContext
                                        ? viewModel.operationAccessError("dartLaunch") : "请等待本局身份。"
  readonly property bool canReview: !accessError && targetId > 0 && reading.reviewLaunch === true
  property var review: null
  property string refusal: ""

  function clearReview()
  {
    review = null
    refusal = ""
    opened.clear()
    stock.clear()
  }

  function submit()
  {
    const order = review
    clearReview()
    if (order) {
      refusal = viewModel.confirmDartLaunch(order.context, order.previousId, order.target,
                                            order.opened, order.stock, true)
    }
  }

  onVisibleChanged: if (!visible) clearReview()
  onCanReviewChanged: clearReview()
  onTargetIdChanged: clearReview()
  onLastIdChanged: clearReview()
  Connections {
    target: root.viewModel
    function onDraftContextChanged()
    {
      root.clearReview()
    }
  }

  Label {
    Layout.fillWidth: true
    wrapMode: Text.Wrap
    color: "#526078"
    text: root.accessError || (root.canReview
      ? "发射前核实官方时刻、当前窗口和余镖。请填完全开闸时比赛已过的秒数，不能填倒计时或本机收包时间。"
      : "发射确认需有效目标及闸门完全开启。")
  }
  Flow {
    Layout.fillWidth: true
    visible: root.canReview
    spacing: 6
    TextField {
      id: opened
      objectName: "dartOpenedSeconds"
      Accessible.id: objectName
      Accessible.name: "完全开启时比赛已过秒数"
      placeholderText: "完全开启时已过秒数"
      inputMethodHints: Qt.ImhDigitsOnly
      onTextChanged: root.review = null
    }
    TextField {
      id: stock
      objectName: "dartRemainingStock"
      Accessible.id: objectName
      Accessible.name: "实际剩余飞镖枚数"
      placeholderText: "实际余镖（枚）"
      inputMethodHints: Qt.ImhDigitsOnly
      onTextChanged: root.review = null
    }
    Button {
      objectName: "reviewDartLaunch"
      Accessible.id: objectName
      text: "已核实当前窗口与余镖"
      enabled: opened.text.length > 0 && stock.text.length > 0
      onClicked: {
        root.refusal = ""
        root.review = { context: root.viewModel.draftContext, previousId: root.lastId,
                        target: root.targetId, opened: opened.text, stock: stock.text }
      }
    }
    Button {
      objectName: "confirmDartLaunch"
      Accessible.id: objectName
      text: "确认发射一次 · " + (root.reading.target ?? "")
      enabled: !!root.review
      onClicked: root.submit()
    }
  }
  Label {
    objectName: "dartLaunchProgress"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    wrapMode: Text.Wrap
    visible: text.length > 0
    color: root.refusal ? "#8b3b0f" : "#304d70"
    text: root.refusal || root.lastLaunch?.text || ""
  }
}
