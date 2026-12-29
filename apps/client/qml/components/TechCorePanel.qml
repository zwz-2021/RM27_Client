import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  objectName: "techCorePanel"
  required property ClientViewModel viewModel
  readonly property bool choosing: timing.item?.choosing ?? false
  readonly property bool matched: viewModel.heavySeat && viewModel.sessionReading.identityReady === true
  readonly property var reading: matched ? viewModel.techCoreReading : ({})
  readonly property var command: matched ? viewModel.commandStates.assembly : null
  Layout.fillWidth: true
  spacing: 12

  SheetTabs {
    id: sections
    prefix: "coreTab"
    labels: ["核心与步骤", "选档条件与收益", "装配区保护", "流程时限"]
  }
  TaskText {
    visible: !root.matched
    text: "等待重装身份匹配。"
    color: Theme.amber
  }

  GridLayout {
    Layout.fillWidth: true
    columns: width >= 845 ? 2 : 1
    uniformCellWidths: true
    columnSpacing: 14
    rowSpacing: 12
    visible: sections.currentIndex === 0 && root.matched

    ColumnLayout {
      Layout.fillWidth: true
      Layout.preferredWidth: 1
      Layout.alignment: Qt.AlignTop
      spacing: 12
      ReadingGroup {
        heading: "科技核心"
        summary: root.reading.freshness ?? "等待同步"
        summaryId: "techCoreFreshness"
        summaryColor: root.reading.attention ? Theme.amber : Theme.aqua
        TaskValue { caption: "最高可选难度"; value: root.reading.difficulty ?? "—" }
        TaskValue { caption: "核心位置"; value: root.reading.position ?? "—" }
        TaskValue { caption: "能量单元放入"; value: root.reading.putin ?? "—" }
        TaskValue { caption: "能量单元平移"; value: root.reading.move ?? "—" }
        TaskValue { caption: "能量单元旋转"; value: root.reading.rotate ?? "—" }
      }
      ReadingGroup {
        heading: "本局装配"
        summary: "G　核对操作"
        summaryColor: Theme.muted
        TaskValue { caption: "最近结果"; value: root.reading.assemblyResult ?? "—" }
        TaskValue { caption: "进入缓冲期通知"; value: root.reading.bufferEntry ?? "—" }
        TaskText {
          text: "结果不带请求号。收到进入通知也不能确认仍在缓冲期。"
          color: Theme.muted
          font.pixelSize: 14
        }
        CommandReceipt {
          objectName: "assemblyRequestStatus"
          command: root.command
          actionText: (root.command?.operationText ?? "") + "　·　" + (root.command?.difficulty ?? "—") + " 级"
        }
      }
    }

    ColumnLayout {
      Layout.fillWidth: true
      Layout.preferredWidth: 1
      Layout.alignment: Qt.AlignTop
      spacing: 12
      ReadingGroup {
        heading: "条件读数"
        summary: "按实际装配核对"
        summaryColor: Theme.amber
        TaskValue { caption: "对方核心"; value: root.reading.enemy ?? "—" }
        TaskText {
          text: root.reading.opponentRule ?? ""
          color: Theme.muted
          font.pixelSize: 14
        }
        // 最高难度不等于正在执行的难度，不用两项实收秒数启动本地倒计时。
        TaskValue { caption: "总剩余　·　仅四级装配"; value: root.reading.total ?? "—" }
        TaskValue { caption: "步骤间隔　·　四级或战亡缓冲"; value: root.reading.step ?? "—" }
      }
      ReadingGroup {
        heading: "分级步骤"
        Repeater {
          model: root.reading.steps ?? []
          delegate: TaskText {
            required property var modelData
            objectName: "assemblySteps" + modelData.difficulty
            text: modelData.text
          }
        }
        TaskText {
          text: "各档都需选档和确认。三级、四级分别核对 P、Q 轴旋转，确认后不得再干预单元。"
          color: Theme.muted
          font.pixelSize: 14
        }
      }
    }
  }

  Loader {
    Layout.fillWidth: true
    active: sections.currentIndex === 1 && root.matched
    visible: active
    sourceComponent: AssemblyLimits { reading: root.reading }
  }
  Loader {
    Layout.fillWidth: true
    active: sections.currentIndex === 2 && root.matched && root.viewModel.draftContext.length > 0
    visible: active
    sourceComponent: AssemblyProtectionReview { viewModel: root.viewModel }
  }
  Loader {
    id: timing
    Layout.fillWidth: true
    active: sections.currentIndex === 3 && root.matched && root.viewModel.draftContext.length > 0
    visible: active
    sourceComponent: AssemblyTimingReview { viewModel: root.viewModel }
  }
  TaskText {
    visible: root.matched && sections.currentIndex >= 2 && root.viewModel.draftContext.length === 0
    text: "等待当前局次同步，暂不能核对。"
    color: Theme.amber
  }
}
