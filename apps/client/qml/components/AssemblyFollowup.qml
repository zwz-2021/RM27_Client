pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var command: viewModel.commandStates.assembly
  readonly property var core: viewModel.techCoreReading
  required property bool cancelling
  readonly property bool withdrawal: cancelling && viewModel.staticReading.reportsDeath === true
  readonly property bool retry: !cancelling && command?.operation === 1
  readonly property bool needsTime: retry || withdrawal
  readonly property int fixedLevel: command?.difficulty ?? 0
  property int selectedLevel: 0
  readonly property int level: fixedLevel || selectedLevel
  readonly property var step: core.steps?.[level - 1]
  readonly property bool dual: !cancelling && step?.dualCore === true
  readonly property string reportedSteps: step?.text ?? ""
  signal back()
  Layout.fillWidth: true
  spacing: 8

  AssemblySubmission {
    id: submission
    viewModel: root.viewModel
    action: root.cancelling ? "cancel" : "confirm"
  }

  function resetChecks() {
    submission.clear()
    checkedSite.checked = false
  }

  function selectLevel(choice) {
    resetChecks()
    pair.checked = false
    selectedLevel = choice
  }

  onReportedStepsChanged: if (submission.ready) resetChecks()

  TaskText {
    text: root.fixedLevel ? "本次装配   ·   " + root.level + " 级" : "中途接入   ·   核实本次实际难度"
    font.bold: true
  }
  RowLayout {
    Layout.fillWidth: true
    visible: root.fixedLevel === 0
    spacing: 8
    Repeater {
      model: 4
      GlassButton {
        required property int index
        objectName: "currentLevel" + (index + 1)
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        selected: root.level === index + 1
        text: (index + 1) + " 级"
        onClicked: root.selectLevel(selected ? 0 : index + 1)
      }
    }
  }
  TaskText {
    visible: !root.cancelling && !!root.step
    text: root.reportedSteps
    font.pixelSize: 14
    color: Theme.muted
  }
  TaskValue {
    visible: root.dual
    caption: "总剩余 / 步骤间隔"
    value: (root.core.total ?? "—") + " / " + (root.core.step ?? "—")
    ink: Theme.aqua
  }
  GlassCheck {
    id: pair
    objectName: "verifyDualCore"
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    visible: root.dual
    text: "已核实双核心总窗与步骤协作间隔"
    onToggled: root.resetChecks()
  }
  TaskText {
    visible: root.needsTime
    text: root.withdrawal ? "按本局时钟填实际战亡毫秒，须在 15 秒内撤离。不能用收到通知的时刻代替。"
                          : "仅现场确认失败后重试。请填失败时的比赛已用毫秒，满 1 秒才可再确认。"
    font.pixelSize: 14
    color: Theme.amber
  }
  GlassField {
    id: actualTime
    Layout.fillWidth: true
    objectName: root.withdrawal ? "assemblyDeathAt" : "assemblyFailedAt"
    visible: root.needsTime
    placeholderText: root.withdrawal ? "战亡时的比赛已用毫秒" : "确认失败时刻（毫秒）"
    inputMethodHints: Qt.ImhDigitsOnly
    validator: RegularExpressionValidator { regularExpression: /[0-9]{0,10}/ }
    onTextChanged: if (submission.ready) root.resetChecks()
  }
  GlassCheck {
    id: checkedSite
    objectName: "verifyAssemblyConditions"
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    enabled: root.level > 0 && (!root.dual || pair.checked) && (!root.needsTime || !!actualTime.text)
    text: root.cancelling ? "已核实本次难度，仍需取消且允许回收"
          : root.step?.rotation && root.step.rotation !== "notRequired"
          ? "已核实难度、检卡和全部步骤，含 P、Q 两轴旋转"
          : "已核实本次难度、检卡和全部步骤"
    onToggled: {
      submission.verify(root.level, checked, pair.checked, actualTime.text)
      if (!submission.ready)
        checked = false
    }
  }
  TaskText {
    text: submission.refusal || (root.cancelling ? "取消请求不能证明核心已回收。" : "确认后不得再干预能量单元。")
    color: Theme.amber
    font.pixelSize: 14
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 8
    GlassButton {
      objectName: "backToAssembly"
      text: "返回"
      onClicked: root.back()
    }
    GlassButton {
      objectName: root.cancelling ? "cancelAssembly" : "finishAssembly"
      Layout.fillWidth: true
      enabled: submission.ready && checkedSite.checked
      highlighted: enabled
      accent: root.cancelling ? Theme.amber : Theme.aqua
      text: root.level ? (root.cancelling ? "取消装配" : "确认装配") + "  ·  " + root.level + " 级"
                       : "请核实难度"
      onClicked: {
        checkedSite.checked = false
        submission.submit()
      }
    }
  }
}
