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
  Layout.fillWidth: true
  spacing: 9

  TaskText {
    objectName: "assemblyCardCheck"
    // RobotModuleStatus.rfid 只表示硬件状态，不能替代串口 0x0209 的分区检卡位。
    text: "装配区检卡未同步   ·   请现场核实"
    color: Theme.aqua
    font.bold: true
    font.pixelSize: 14
  }
  TaskValue {
    caption: "科技核心"
    value: root.core.freshness ?? "等待同步"
    ink: root.core.attention ? Theme.amber : Theme.white
  }
  TaskValue { caption: "核心位置"; value: root.core.position ?? "" }
  TaskValue { caption: "能量单元放入"; value: root.core.putin ?? "" }
  TaskValue { caption: "平移"; value: root.core.move ?? "" }
  TaskValue { caption: "旋转"; value: root.core.rotate ?? "" }
  Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
  TaskValue { caption: "可选难度上限"; value: root.core.difficulty ?? "" }
  TaskValue { caption: "时间解锁上限"; value: root.core.timeLimit ?? "" }
  TaskText {
    objectName: "assemblyAccess"
    text: root.accessError
    visible: text.length > 0
    color: Theme.amber
    font.pixelSize: 14
  }
}
