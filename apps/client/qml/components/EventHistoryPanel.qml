import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel

  padding: 20

  ColumnLayout {
    anchors.fill: parent
    spacing: 10

    StatusSummary {
      key: "eliminationEvent"
      heading: "最近一次比赛淘汰"
      status: root.viewModel.eliminationEventStatus
      summary: root.viewModel.eliminationEventSummary
    }
    StatusSummary {
      key: "heavyBufferEvent"
      heading: "最近一次进入强制退出缓冲期"
      status: root.viewModel.heavyBufferEventStatus
      summary: root.viewModel.heavyBufferEventSummary
    }
    StatusSummary {
      key: "assemblyResultEvent"
      heading: "最近一次装配结果"
      status: root.viewModel.assemblyResultEventStatus
      summary: root.viewModel.assemblyResultEventSummary
    }
    StatusSummary {
      key: "moduleInstalledEvent"
      heading: "最近一次重装安装 42 mm 模块"
      status: root.viewModel.moduleInstalledEventStatus
      summary: root.viewModel.moduleInstalledEventSummary
    }
    StatusSummary {
      key: "destroyedOutpostEvent"
      heading: "最近一次前哨站被摧毁"
      status: root.viewModel.destroyedOutpostEventStatus
      summary: root.viewModel.destroyedOutpostEventSummary
    }
    StatusSummary {
      key: "stoppedOutpostEvent"
      heading: "最近一次对方前哨站停转"
      status: root.viewModel.stoppedOutpostEventStatus
      summary: root.viewModel.stoppedOutpostEventSummary
    }
    StatusSummary {
      key: "baseArmorEvent"
      heading: "最近一次对方基地护甲展开"
      status: root.viewModel.baseArmorEventStatus
      summary: root.viewModel.baseArmorEventSummary
    }
    StatusSummary {
      key: "dartHitEvent"
      heading: "最近一次飞镖命中"
      status: root.viewModel.dartHitEventStatus
      summary: root.viewModel.dartHitEventSummary
    }
    StatusSummary {
      key: "dartGateEvent"
      heading: "最近一次对方飞镖闸门开启"
      status: root.viewModel.dartGateEventStatus
      summary: root.viewModel.dartGateEventSummary
    }
    StatusSummary {
      key: "baseAttackedEvent"
      heading: "最近一次己方基地遭到攻击"
      status: root.viewModel.baseAttackedEventStatus
      summary: root.viewModel.baseAttackedEventSummary
    }

    // 本局历史按实收顺序展示，不能用各类最近一条拼接。
    Label {
      Layout.fillWidth: true
      text: "本局比赛通知（最近 5 条，旧到新）"
      font.bold: true
      wrapMode: Text.Wrap
    }
    Label {
      Layout.fillWidth: true
      objectName: "eventHistorySummary"
      Accessible.id: objectName
      text: root.viewModel.eventHistorySummary
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }

    StatusSummary {
      key: "outpostEvent"
      heading: "最近一次前哨阵地控制变化"
      status: root.viewModel.outpostEventStatus
      summary: root.viewModel.outpostEventSummary
    }
    StatusSummary {
      key: "baseEvent"
      heading: "最近一次基地阵地控制变化"
      status: root.viewModel.baseEventStatus
      summary: root.viewModel.baseEventSummary
    }
    StatusSummary {
      key: "runeEvent"
      heading: "最近一次能量机关激活"
      status: root.viewModel.runeEventStatus
      summary: root.viewModel.runeEventSummary
    }
    StatusSummary {
      key: "runeResultEvent"
      heading: "最近一次大能量机关成功激活结果"
      status: root.viewModel.runeResultEventStatus
      summary: root.viewModel.runeResultEventSummary
    }
  }
}
