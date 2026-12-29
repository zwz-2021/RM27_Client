pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

GridLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property bool choosing: choice.popup.visible
  property string context: ""
  property var result: null
  readonly property var intervals: [
    { key: "retry", label: "确认重试", first: "确认未通过", second: "再次确认" },
    { key: "missingCard", label: "连续缺卡", first: "开始未检出", second: "仍未检出" },
    { key: "withdrawal", label: "战亡撤离", first: "装配时战亡", second: "核对时刻" },
    { key: "dualCore", label: "四级总窗", first: "核心到位", second: "双方完成" },
    { key: "pairedStep", label: "四级同一步", first: "核心一完成", second: "核心二完成" }
  ]
  readonly property var interval: intervals[choice.currentIndex] ?? intervals[0]

  readonly property bool paired: interval.key === "pairedStep"
  readonly property bool attention: !!result?.error || ["late", "waiting", "deadlineReached"].includes(result?.state)
  Layout.fillWidth: true
  columns: width >= 815 ? 2 : 1
  uniformCellWidths: true
  columnSpacing: 14
  rowSpacing: 12

  function clearFields() {
    first.clear()
    second.clear()
    step.clear()
    result = null
    context = viewModel.draftContext
  }

  Component.onCompleted: clearFields()
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.clearFields() }
  }

  component TimeInput: GlassField {
    Layout.minimumWidth: 0
    Layout.fillWidth: true
    Accessible.name: placeholderText
    inputMethodHints: Qt.ImhDigitsOnly
    validator: RegularExpressionValidator { regularExpression: /[0-9]+/ }
    onTextChanged: root.result = null
  }

  ReadingGroup {
    heading: "流程时限"
    summary: "本局比赛已用毫秒"
    GridLayout {
      Layout.fillWidth: true
      columns: width >= 340 ? 2 : 1
      columnSpacing: 15
      rowSpacing: 8
      TaskText { Layout.fillWidth: false; text: "核对项目" }
      GlassChoice {
        id: choice
        objectName: "assemblyInterval"
        Accessible.name: "装配时限核对项"
        model: root.intervals
        textRole: "label"
        currentIndex: 0
        onActivated: root.clearFields()
      }
      TaskText { Layout.fillWidth: false; text: root.interval.first }
      TimeInput {
        id: first
        objectName: "assemblyStartMs"
        placeholderText: root.interval.first + "（ms）"
      }
      TaskText { Layout.fillWidth: false; text: root.interval.second }
      TimeInput {
        id: second
        objectName: "assemblyEndMs"
        placeholderText: root.interval.second + "（ms）"
      }
      TaskText { Layout.fillWidth: false; visible: root.paired; text: "步骤编号" }
      TimeInput {
        id: step
        visible: root.paired
        objectName: "assemblyStepNumber"
        placeholderText: "步骤编号 1–6"
        validator: IntValidator { bottom: 1; top: 6 }
      }
    }
    TaskText {
      text: "只填同一次装配的数据，扣除暂停。" + (root.paired ? "两个核心的完成时刻不分先后。"
            : root.interval.key === "missingCard" ? "中途重新检出后须重新起算。" : "按先后顺序填写。")
      color: Theme.muted
      font.pixelSize: 14
    }
    GlassButton {
      objectName: "checkAssemblyTiming"
      Layout.fillWidth: true
      text: "核对时限"
      enabled: root.context.length > 0 && first.acceptableInput && second.acceptableInput
               && (!root.paired || step.acceptableInput)
      onClicked: root.result = root.viewModel.reviewAssemblyTiming(root.context, root.interval.key,
                                                                 first.text, second.text, Number(step.text))
    }
  }
  ReadingGroup {
    heading: "本机核对结果"
    summary: root.interval.label
    summaryColor: root.attention ? Theme.amber : Theme.aqua
    SampleValue {
      caption: "实际间隔"
      reading: root.result?.intervalMs
      unit: " ms"
      visible: reading !== undefined
    }
    SampleValue {
      caption: "规则时限"
      reading: root.result?.limitMs
      unit: " ms"
      visible: reading !== undefined
    }
    TaskText {
      objectName: "assemblyTimingResult"
      text: root.result?.error || root.result?.text || "等待核对"
      color: root.attention ? Theme.amber : root.result ? Theme.white : Theme.muted
      font.bold: !!root.result
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
    TaskText {
      text: "确认后不得再干预能量单元。抓取后战亡须手动取消装配并及时撤离。实际回收和操作许可请另行核实。"
      color: Theme.muted
      font.pixelSize: 14
    }
  }
}
