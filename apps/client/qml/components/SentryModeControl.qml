pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
  readonly property var reading: viewModel.sentryReading
  readonly property var report: reading.modeReport ?? ({})
  readonly property var request: viewModel.commandStates.sentryMode
  readonly property string previousId: request?.requestId ?? "0"
  readonly property string selectionError: reading.modeSelectionError ?? "等待本席身份"
  property var draft: null
  property string refusal: ""
  padding: 12
  background: Rectangle {
    radius: 8
    border.color: "#cddbeb"
    color: "#ffffff"
  }

  function resetDraft()
  {
    draft = null
    refusal = ""
  }

  function choose(mode)
  {
    const cancel = draft?.mode === mode
    resetDraft()
    if (cancel) return
    const review = viewModel.reviewSentryMode(mode)
    if (review.error) {
      refusal = review.error
    } else {
      draft = review
    }
  }

  function submit()
  {
    const review = draft
    resetDraft()
    if (!review) return
    refusal = viewModel.selectSentryMode(review.context, review.previousId, review.mode)
  }

  // 新同步只刷新实收栏。待确认的方式必须来自这次主动点选。
  onVisibleChanged: if (!visible) resetDraft()
  onPreviousIdChanged: resetDraft()
  onSelectionErrorChanged: resetDraft()
  Connections {
    target: root.viewModel
    function onDraftContextChanged()
    {
      root.resetDraft()
    }
  }

  component Notice: Label {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Accessible.id: objectName
    Accessible.name: text
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
    color: "#304d70"
  }

  ColumnLayout {
    anchors.fill: parent
    spacing: 7
    Notice {
      font.bold: true
      font.pixelSize: 16
      text: "哨兵控制方式  ·  " + (root.reading.selectionWindow ?? "时段未知")
    }
    Notice {
      objectName: "sentryModeReceived"
      text: "实收  ·  " + (root.report.text ?? "未收到方式同步")
            + (root.report.surchargeCoins !== undefined
               ? "    每次干预预计另付 " + root.report.surchargeCoins + " 金币" : "")
    }
    Notice {
      objectName: "sentryModeProgress"
      visible: !!root.request
      text: root.request ? "本机选择  ·  " + root.request.modeLabel + "  ·  " + root.request.text : ""
    }
    Notice {
      objectName: "sentryModeExplanation"
      text: root.refusal || root.selectionError
            || "自检开始后截止。未选择时按规则开赛默认自动，实际方式以官方端为准。"
      color: root.refusal || root.selectionError ? "#91400b" : "#526078"
    }
    Flow {
      Layout.fillWidth: true
      spacing: 8
      visible: !root.selectionError
      Button {
        objectName: "sentryChooseAutomatic"
        Accessible.id: objectName
        text: "自动"
        highlighted: root.draft?.mode === "automatic"
        onClicked: root.choose("automatic")
      }
      Button {
        objectName: "sentryChooseSemiAutomatic"
        Accessible.id: objectName
        text: "半自动"
        highlighted: root.draft?.mode === "semiAutomatic"
        onClicked: root.choose("semiAutomatic")
      }
      Button {
        objectName: "sentryConfirmMode"
        Accessible.id: objectName
        text: root.draft ? "确认选择" + root.draft.label : "确认选择"
        enabled: !!root.draft
        onClicked: root.submit()
      }
    }
  }
}
