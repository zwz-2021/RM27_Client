import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.dartReading
  readonly property var gateState: viewModel.commandStates.dartGate
  readonly property int targetId: reading.targetId ?? 0
  readonly property int generatedCount: reading.generatedCount ?? 0
  readonly property string accessError: viewModel.draftContext
                                        ? viewModel.operationAccessError("dartGate") : "请等待本局身份。"
  readonly property bool canReview: !accessError && targetId > 0 && reading.reviewOpening === true
  property string refusal: ""
  property string context: ""
  property int remaining: 0

  function clearReview()
  {
    remaining = 0
    context = ""
    refusal = ""
  }

  function submit()
  {
    const verified = remaining
    const draft = context
    clearReview()
    refusal = viewModel.openDartGate(draft, targetId, verified, true)
  }

  onVisibleChanged: clearReview()
  onCanReviewChanged: clearReview()
  onTargetIdChanged: clearReview()
  onGeneratedCountChanged: clearReview()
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
      ? "开闸前请核对官方实际余量。首次关闸后须等冷却结束，无法确认时请勿提交。"
      : "等待有效目标、闭闸和本局开闸机会。")
  }
  Flow {
    Layout.fillWidth: true
    spacing: 6
    visible: root.canReview
    Repeater {
      model: root.generatedCount
      Button {
        required property int index
        objectName: "verifyDartRemaining" + (index + 1)
        Accessible.id: objectName
        text: "核实剩余 " + (index + 1) + " 次"
        highlighted: root.remaining === index + 1
        onClicked: {
          root.clearReview()
          root.context = root.viewModel.draftContext
          root.remaining = index + 1
        }
      }
    }
    Button {
      objectName: "requestDartGate"
      Accessible.id: objectName
      text: "确认当前无冷却并开闸 · " + (root.reading.target ?? "")
      enabled: root.remaining > 0 && root.gateState?.observation !== "waiting"
      onClicked: root.submit()
    }
  }
  Label {
    objectName: "dartGateProgress"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    wrapMode: Text.Wrap
    visible: text.length > 0
    color: root.refusal ? "#8b3b0f" : "#304d70"
    text: root.refusal || root.gateState?.text || ""
  }
}
