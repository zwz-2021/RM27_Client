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
  property bool choosing: false
  onRequestIdChanged: choosing = false
  Layout.fillWidth: true
  spacing: 8

  TaskText {
    objectName: "assemblyCardCheck"
    // RobotModuleStatus.rfid 只表示硬件状态，不能替代串口 0x0209 的分区检卡位。
    text: "装配区检卡未同步   ·   请现场核实"
    color: Theme.aqua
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
    caption: "放入 / 平移 / 旋转"
    value: [root.core.putin, root.core.move, root.core.rotate]
           .map(value => value?.split(" · ").pop() ?? "—").join(" / ")
  }
  TaskValue {
    caption: "可选上限 / 时间上限"
    value: (root.core.difficulty ?? "—") + " / " + (root.core.timeLimit ?? "—")
  }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }

  CommandReceipt {
    command: root.command
    actionText: root.command?.operationText
                ? root.command.operationText + "  ·  " + root.command.difficulty + " 级" : ""
  }
  Loader {
    Layout.fillWidth: true
    active: !root.accessError && (!root.requestId || root.choosing)
    visible: active
    sourceComponent: AssemblyStart { viewModel: root.viewModel }
  }
  GlassButton {
    Layout.fillWidth: true
    objectName: "reselectStart"
    visible: !root.accessError && !!root.requestId && !root.choosing
    enabled: root.command?.delivery !== "submitted" && root.command?.observation !== "waiting"
    text: "重新核对选档"
    onClicked: root.choosing = true
  }
  TaskText {
    objectName: "assemblyAccess"
    text: root.accessError
    visible: text.length > 0
    color: Theme.amber
    font.pixelSize: 14
  }
}
