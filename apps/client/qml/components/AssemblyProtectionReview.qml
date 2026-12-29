pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

GridLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var record: viewModel.techCoreReading.protectionReview ?? ({})
  readonly property bool known: record.known === true
  readonly property bool canRecord: context.length > 0 && elapsed.acceptableInput && highest.acceptableInput
                                    && (known || baseline.acceptableInput) && !clearing
  property string feedback: ""
  property string context: ""
  property bool clearing: false
  Layout.fillWidth: true
  columns: width >= 840 ? 2 : 1
  uniformCellWidths: true
  columnSpacing: 14
  rowSpacing: 12

  function resetDraft() {
    elapsed.clear()
    highest.clear()
    baseline.clear()
    feedback = ""
    clearing = false
    context = viewModel.draftContext
  }

  function recordAt(assembling, zoneActive) {
    if (!canRecord)
      return
    // 首条必须提供现场基准。后续累计和升级归零都交给同一会话规则。
    const error = viewModel.recordAssemblyProtection(context, elapsed.text, Number(highest.text),
                                                     assembling, zoneActive, known ? "" : baseline.text)
    if (error)
      feedback = error
    else
      resetDraft()
  }

  Component.onCompleted: resetDraft()
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.resetDraft() }
  }

  component NumericField: GlassField {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Accessible.name: placeholderText
    inputMethodHints: Qt.ImhDigitsOnly
    validator: RegularExpressionValidator { regularExpression: /[0-9]+/ }
    onTextEdited: {
      root.clearing = false
      root.feedback = ""
    }
  }

  component RecordButton: GlassButton {
    required property bool assembling
    required property bool zoneActive
    Layout.fillWidth: true
    text: (assembling ? "装配中" : "流程外") + (zoneActive ? " · 已激活" : " · 未激活")
    enabled: root.canRecord
    onClicked: root.recordAt(assembling, zoneActive)
  }

  ReadingGroup {
    heading: "登记现场变化"
    summary: "仅本机核对"
    GridLayout {
      Layout.fillWidth: true
      columns: width >= 340 ? 2 : 1
      columnSpacing: 15
      rowSpacing: 8
      TaskText { Layout.fillWidth: false; text: "比赛已用时间" }
      NumericField {
        id: elapsed
        objectName: "protectionElapsedMs"
        placeholderText: "比赛已用毫秒，扣除暂停"
      }
      TaskText { Layout.fillWidth: false; text: "最高成功难度" }
      NumericField {
        id: highest
        objectName: "protectionHighest"
        placeholderText: "已核实的最高难度（0–4）"
        validator: IntValidator { bottom: 0; top: 4 }
      }
      TaskText { Layout.fillWidth: false; visible: !root.known; text: "已用基准" }
      NumericField {
        id: baseline
        objectName: "protectionBaselineMs"
        visible: !root.known
        placeholderText: "已核实的累计毫秒，含 0"
      }
    }
    TaskText {
      text: "0 级仅指已确认本局尚未成功。选取该时刻的流程与装配区激活状态，点击即记录。"
      color: Theme.muted
      font.pixelSize: 14
    }
    GridLayout {
      Layout.fillWidth: true
      columns: width >= 340 ? 2 : 1
      columnSpacing: 8
      rowSpacing: 8
      RecordButton { objectName: "recordProtectionActive"; assembling: true; zoneActive: true }
      RecordButton { objectName: "recordProtectionOutside"; assembling: true; zoneActive: false }
      RecordButton { objectName: "recordProtectionIdle"; assembling: false; zoneActive: true }
      RecordButton { objectName: "recordProtectionOff"; assembling: false; zoneActive: false }
    }
    TaskText {
      objectName: "protectionFeedback"
      visible: !!text
      text: root.feedback
      color: Theme.amber
    }
  }

  ReadingGroup {
    heading: "累计保护"
    summaryId: "assemblyProtectionBalance"
    summary: root.known ? "剩余 " + root.record.remainingMs + " ms" : "累计未知"
    summaryColor: root.known && root.record.remainingMs > 0 ? Theme.aqua : Theme.amber
    ColumnLayout {
      visible: root.known
      Layout.fillWidth: true
      spacing: 8
      SampleValue { caption: "最后核对时刻"; reading: root.record.elapsedMs; unit: " ms" }
      SampleValue { caption: "最高成功难度"; reading: root.record.highestSuccess; unit: " 级" }
      TaskValue {
        caption: "记录状态"
        value: (root.record.assembling ? "装配中" : "流程外")
               + (root.record.zoneActive ? " · 已激活" : " · 未激活")
      }
      SampleValue { caption: "累计已用"; reading: root.record.usedMs; unit: " ms" }
    }
    TaskText {
      text: "累计上限 " + (root.record.limitMs ?? "—") + " ms。离区再入续计，最高成功难度提高才归零。四级装配总窗另算。"
      color: Theme.muted
      font.pixelSize: 14
    }
    TaskText {
      text: root.clearing ? "清除后须按现场已用量重建基准。确定清除记录？"
                          : "只核对到最后一条记录，无法确认实际无敌或发射机构断电。"
      color: root.clearing ? Theme.amber : Theme.muted
      font.pixelSize: 14
    }
    RowLayout {
      visible: root.known
      Layout.fillWidth: true
      GlassButton {
        visible: root.clearing
        objectName: "confirmClearProtection"
        text: "确认清除"
        implicitWidth: 135
        onClicked: {
          const error = root.viewModel.clearAssemblyProtection(root.context)
          root.resetDraft()
          root.feedback = error
        }
      }
      Item { Layout.fillWidth: true }
      GlassButton {
        objectName: "clearProtectionReview"
        text: root.clearing ? "保留记录" : "清除核对记录"
        implicitWidth: 144
        onClicked: root.clearing = !root.clearing
      }
    }
  }
}
