import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var core: viewModel.techCoreReading
  readonly property string accessError: viewModel.draftContext
                                        ? viewModel.operationAccessError("assembly") : "等待本席身份"
  readonly property var command: viewModel.commandStates.assembly
  readonly property string requestId: command?.requestId ?? ""
  readonly property bool dead: viewModel.staticReading.reportsDeath === true
  readonly property bool alive: viewModel.staticReading.reportsAlive === true
  readonly property bool motion: core.motionReported === true
  readonly property bool waiting: command?.delivery === "submitted" || command?.observation === "waiting"
  readonly property bool showStart: alive && !accessError && (page === "start" || (!requestId && !motion && !page))
  property string page: ""
  onRequestIdChanged: page = ""
  onMotionChanged: page = ""
  onAccessErrorChanged: page = ""
  Layout.fillWidth: true
  spacing: 8

  TaskText {
    objectName: "assemblyCardCheck"
    // RobotModuleStatus.rfid 只表示硬件状态，不能替代串口 0x0209 的分区检卡位。
    text: root.dead ? "战亡   ·   仅可核对撤离与取消" : "装配区检卡未同步   ·   请现场核实"
    color: root.dead ? Theme.amber : Theme.aqua
    font.bold: true
    font.pixelSize: 14
  }
  TaskValue { caption: "核心位置"; value: root.core.position ?? "" }
  TaskText {
    visible: root.core.attention || !root.core.position || root.core.position === "—"
    text: root.core.freshness ?? "等待同步"
    color: Theme.amber
  }
  TaskValue {
    visible: !root.page || root.showStart
    caption: "放入 / 平移 / 旋转"
    value: [root.core.putin, root.core.move, root.core.rotate]
           .map(value => value?.split(" · ").pop() ?? "—").join(" / ")
  }
  TaskValue {
    visible: !root.dead && root.core.opponentApplicable === true
    caption: "对方核心"
    value: root.core.enemy ?? ""
  }
  TaskValue {
    visible: !root.dead && (!root.page || root.showStart)
    caption: "可选上限 / 时间上限"
    value: (root.core.difficulty ?? "—") + " / " + (root.core.timeLimit ?? "—")
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }

  TaskText {
    visible: root.core.bufferEntryReported === true
    text: "本局收到进入缓冲通知，当前剩余时间未知。"
    color: Theme.amber
    font.pixelSize: 14
  }
  CommandReceipt {
    visible: !!root.requestId && !root.page
    command: root.command
    actionText: root.command?.operationText
                ? root.command.operationText + "  ·  " + root.command.difficulty + " 级" : ""
  }
  ColumnLayout {
    Layout.fillWidth: true
    visible: !root.page && root.core.assemblyResultCode !== undefined
    spacing: 4
    TaskText {
      objectName: "latestAssemblyResult"
      text: "本局最近装配结果   ·   " + (root.core.assemblyResult ?? "未收到")
      font.bold: true
      color: Theme.aqua
    }
    TaskText {
      text: "通知未带请求号，无法关联到本次操作。"
      color: Theme.muted
      font.pixelSize: 14
    }
  }
  Loader {
    Layout.fillWidth: true
    active: root.showStart
    visible: active
    sourceComponent: AssemblyStart { viewModel: root.viewModel }
  }
  Loader {
    Layout.fillWidth: true
    active: root.page === "confirm" || root.page === "cancel"
    visible: active
    sourceComponent: AssemblyFollowup {
      cancelling: root.page === "cancel"
      viewModel: root.viewModel
      onBack: root.page = ""
    }
  }
  GlassButton {
    Layout.fillWidth: true
    objectName: "reviewCurrentAssembly"
    visible: root.alive && !root.accessError && !root.page && root.motion && root.command?.operation !== 2
    enabled: !root.waiting
    text: root.command?.operation === 1 ? "核实失败后重试" : "核对装配步骤"
    onClicked: root.page = "confirm"
  }
  GlassButton {
    Layout.fillWidth: true
    objectName: "reviewCancellation"
    visible: !root.accessError && !root.page && root.motion && root.command?.operation !== 2
             && (root.dead || (root.alive && root.command?.operation !== 1))
    // 战亡允许核对撤离，但不能抢占还未交付的传输。
    enabled: root.command?.delivery !== "submitted" && (root.dead || !root.waiting)
    text: root.dead ? "核对战亡撤离" : "核对取消装配"
    accent: Theme.amber
    onClicked: root.page = "cancel"
  }
  GlassButton {
    Layout.fillWidth: true
    objectName: "reselectStart"
    visible: root.alive && !root.accessError && !root.showStart && !root.page
    enabled: !root.waiting && root.core.selectionBlocks?.some(reason => !reason) === true
    text: "重新核对选档"
    onClicked: root.page = "start"
  }
  GlassButton {
    Layout.fillWidth: true
    visible: root.page === "start"
    text: "返回本次装配"
    onClicked: root.page = ""
  }
  TaskText {
    objectName: "assemblyAccess"
    text: root.accessError
    visible: text.length > 0
    color: Theme.amber
    font.pixelSize: 14
  }
}
