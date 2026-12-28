pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var record: viewModel.techCoreReading.protectionReview ?? ({})
  property string feedback: ""
  property string context: ""
  property bool clearing: false

  function resetDraft()
  {
    elapsed.clear()
    highest.clear()
    baseline.clear()
    feedback = ""
    clearing = false
    context = viewModel.draftContext
  }

  function recordAt(assembling, zoneActive)
  {
    const error = viewModel.recordAssemblyProtection(context, elapsed.text, Number(highest.text),
                                                     assembling, zoneActive, record.known ? "" : baseline.text)
    if (error) {
      feedback = error
      return
    }
    resetDraft()
  }

  function clearRecord()
  {
    if (!clearing) {
      clearing = true
      feedback = "再次点击清除核对记录，重新建立时须提供已用量。"
      return
    }
    const error = viewModel.clearAssemblyProtection(context)
    resetDraft()
    feedback = error
  }

  Connections {
    target: root.viewModel
    function onDraftContextChanged()
    {
      root.resetDraft()
      edit.expanded = false
    }
  }

  component Note: Label {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    Accessible.id: objectName
    Accessible.name: text
  }

  Note {
    objectName: "assemblyProtectionBalance"
    text: root.record.known
          ? "装配区核对 · 比赛 %1 ms 时已用 %2 ms，剩余 %3 ms。%4，%5。"
              .arg(root.record.elapsedMs).arg(root.record.usedMs).arg(root.record.remainingMs)
              .arg(root.record.assembling ? "装配中" : "流程外").arg(root.record.zoneActive ? "增益区已激活" : "增益区未激活")
          : "装配区无敌累计未知。四级装配总窗单独计算。"
    color: "#29486b"
  }
  Button {
    id: edit
    objectName: "reviewAssemblyProtection"
    Accessible.id: objectName
    property bool expanded: false
    text: expanded ? "收起装配区核对" : "核对装配区累计"
    onClicked: {
      expanded = !expanded
      root.resetDraft()
    }
  }
  Note {
    visible: edit.expanded
    text: "按现场记录逐次填写状态变化。比赛时刻扣除暂停，0 级仅指确认尚未成功。"
          + "累计上限 " + (root.record.limitMs ?? "—") + " ms。仅供本机核对，不能确认实际无敌或发射机构断电。"
  }

  component NumericField: TextField {
    width: 176
    Accessible.id: objectName
    Accessible.name: placeholderText
    inputMethodHints: Qt.ImhDigitsOnly
    validator: RegularExpressionValidator { regularExpression: /[0-9]+/ }
    onTextEdited: {
      root.clearing = false
      root.feedback = ""
    }
  }

  Flow {
    visible: edit.expanded
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 8
    NumericField {
      id: elapsed
      objectName: "protectionElapsedMs"
      placeholderText: "比赛已用毫秒"
    }
    NumericField {
      id: highest
      objectName: "protectionHighest"
      placeholderText: "最高成功难度（0–4）"
      validator: IntValidator { bottom: 0; top: 4 }
    }
    NumericField {
      id: baseline
      objectName: "protectionBaselineMs"
      visible: !root.record.known
      placeholderText: "已核累计毫秒（含 0）"
    }
  }

  component RecordButton: Button {
    required property bool assembling
    required property bool zoneActive
    Accessible.id: objectName
    text: (assembling ? "装配中" : "流程外") + (zoneActive ? " · 已激活" : " · 未激活")
    enabled: root.context.length > 0 && elapsed.acceptableInput && highest.acceptableInput
             && (root.record.known || baseline.acceptableInput) && !root.clearing
    onClicked: root.recordAt(assembling, zoneActive)
  }

  Flow {
    visible: edit.expanded
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 8
    RecordButton {
      objectName: "recordProtectionActive"
      assembling: true
      zoneActive: true
    }
    RecordButton {
      objectName: "recordProtectionOutside"
      assembling: true
      zoneActive: false
    }
    RecordButton {
      objectName: "recordProtectionIdle"
      assembling: false
      zoneActive: true
    }
    RecordButton {
      objectName: "recordProtectionOff"
      assembling: false
      zoneActive: false
    }
    Button {
      visible: !!root.record.known
      objectName: "clearProtectionReview"
      Accessible.id: objectName
      text: root.clearing ? "确认清除" : "清除核对记录"
      onClicked: root.clearRecord()
    }
  }
  Note {
    objectName: "protectionFeedback"
    visible: edit.expanded && text.length > 0
    text: root.feedback
    color: "#8b3b0f"
  }
}
