pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property bool editing: false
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

  function clearFields()
  {
    first.clear()
    second.clear()
    step.clear()
    result = null
    context = viewModel.draftContext
  }

  Connections {
    target: root.viewModel
    function onDraftContextChanged()
    {
      root.editing = false
      root.clearFields()
    }
  }

  component Note: Label {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Accessible.id: objectName
    Accessible.name: text
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
  }

  Note {
    text: "确认装配后不得继续干预能量单元。抓取后战亡，本次装配失败，须手动取消。装配时战亡须及时撤离。"
    color: "#884003"
  }
  Button {
    objectName: "openAssemblyTiming"
    Accessible.id: objectName
    text: root.editing ? "收起时限核对" : "核对装配流程时限"
    onClicked: {
      root.clearFields()
      root.editing = !root.editing
    }
  }
  Note {
    visible: root.editing
    text: "只填同一次装配的比赛已用毫秒，扣除暂停。连续缺卡中途若重新检出，须重新起算。"
          + "核对结果不代表操作许可或实际回收结果。"
  }

  component Input: TextField {
    width: 163
    Accessible.id: objectName
    Accessible.name: placeholderText
    inputMethodHints: Qt.ImhDigitsOnly
    validator: RegularExpressionValidator { regularExpression: /[0-9]+/ }
    onTextChanged: root.result = null
  }

  Flow {
    visible: root.editing
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 8
    ComboBox {
      id: choice
      width: 152
      objectName: "assemblyInterval"
      Accessible.id: objectName
      Accessible.name: "装配时限核对项"
      model: root.intervals
      textRole: "label"
      onActivated: root.clearFields()
    }
    Input {
      id: first
      objectName: "assemblyStartMs"
      placeholderText: root.interval.first + "（ms）"
    }
    Input {
      id: second
      objectName: "assemblyEndMs"
      placeholderText: root.interval.second + "（ms）"
    }
    Input {
      id: step
      objectName: "assemblyStepNumber"
      visible: root.interval.key === "pairedStep"
      placeholderText: "步骤编号 1–6"
      validator: IntValidator { bottom: 1; top: 6 }
    }
    Button {
      objectName: "checkAssemblyTiming"
      Accessible.id: objectName
      text: "核对时限"
      enabled: first.acceptableInput && second.acceptableInput && (!step.visible || step.acceptableInput)
      onClicked: root.result = root.viewModel.reviewAssemblyTiming(root.context, root.interval.key,
                                                                 first.text, second.text, Number(step.text))
    }
  }
  Note {
    objectName: "assemblyTimingResult"
    visible: root.editing && !!root.result
    text: !root.result ? "" : root.result.error || ("相隔 " + root.result.intervalMs + " 毫秒 · " + root.result.text)
    color: root.result?.error ? "#8b3b0f" : "#29486b"
  }
}
