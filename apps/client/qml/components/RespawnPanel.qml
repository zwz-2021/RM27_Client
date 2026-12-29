import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

GridLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property bool matched: viewModel.sessionReading.identityReady === true
  readonly property var injury: viewModel.injuryReading
  readonly property var report: viewModel.respawnReading
  readonly property bool hasInjury: matched && injury.available
  readonly property bool hasRespawn: matched && report.available
  readonly property real ratio: viewModel.respawnProgressRatio
  readonly property bool ground: viewModel.infantrySeat || viewModel.heavySeat
  Layout.fillWidth: true
  columns: width >= 900 && ground ? 2 : 1
  uniformCellWidths: true
  columnSpacing: 18
  rowSpacing: 12

  ReadingGroup {
    heading: "一次存活受伤统计"
    summaryId: "injuryStatus"
    summary: root.matched ? root.viewModel.injuryStatusText : "身份待核"
    summaryColor: root.hasInjury ? Theme.aqua : Theme.amber
    TaskText {
      visible: !root.hasInjury
      text: "等待本机身份与有效伤害报文。"
      color: Theme.muted
    }
    ColumnLayout {
      objectName: "injurySummary"
      Accessible.id: objectName
      Accessible.name: root.hasInjury ? root.viewModel.injurySummary : ""
      visible: root.hasInjury
      Layout.fillWidth: true
      spacing: 9
      SampleValue { caption: "累计受伤"; reading: root.injury.totalDamage }
      SampleValue { caption: "击杀者 ID"; reading: root.injury.killerText }
      Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
      SampleValue { caption: "撞击"; reading: root.injury.collisionDamage }
      SampleValue { caption: "17 mm 弹丸"; reading: root.injury.smallProjectileDamage }
      SampleValue { caption: "42 mm 弹丸"; reading: root.injury.largeProjectileDamage }
      SampleValue { caption: "飞镖溅射"; reading: root.injury.dartSplashDamage }
      SampleValue { caption: "模块离线"; reading: root.injury.moduleOfflineDamage }
      SampleValue { caption: "异常离线"; reading: root.injury.offlineDamage }
      SampleValue { caption: "判罚"; reading: root.injury.penaltyDamage }
      SampleValue { caption: "服务器强制战亡"; reading: root.injury.serverKillDamage }
    }
    TaskText {
      text: "累计值取自裁判报文，缺少的分项不补零。"
      color: Theme.muted
      font.pixelSize: 14
    }
  }

  ReadingGroup {
    objectName: "respawnPanel"
    visible: root.ground
    heading: "复活状态"
    summaryId: "respawnStatus"
    summary: root.matched ? root.viewModel.respawnStatusText : "身份待核"
    summaryColor: root.hasRespawn ? Theme.aqua : Theme.amber
    TaskText {
      objectName: "respawnLife"
      text: root.matched ? root.viewModel.respawnLife : "等待本机静态身份。"
      color: root.viewModel.staticReading.reportsDeath ? Theme.amber : Theme.white
    }
    ColumnLayout {
      objectName: "respawnSummary"
      Accessible.id: objectName
      Accessible.name: root.hasRespawn ? root.viewModel.respawnSummary : ""
      visible: root.hasRespawn
      Layout.fillWidth: true
      spacing: 10
      SampleValue { caption: "待复活"; reading: root.report.isPendingRespawn }
      TaskValue {
        caption: "读条进度"
        value: (root.report.currentRespawnProgress ?? "未提供") + " / "
               + (root.report.totalRespawnProgress ?? "未提供")
      }
      // 只限制进度条的宽度，两个上报数和生命状态各自独立。
      Rectangle {
        Layout.fillWidth: true
        visible: root.ratio >= 0
        height: 7
        color: "#3f5a676e"
        Rectangle {
          height: parent.height
          width: parent.width * Math.max(0, Math.min(1, root.ratio))
          color: Theme.aqua
        }
      }
      SampleValue { caption: "可免费复活"; reading: root.report.canFreeRespawn }
      SampleValue { caption: "可付费复活"; reading: root.report.canPayForRespawn }
      SampleValue { caption: "实收费用"; reading: root.report.goldCostForRespawn; unit: " 金币" }
    }
    TaskText {
      text: root.viewModel.infantrySeat ? "步兵只读，请在官方端操作。" : "返回工作台后按 R 核对复活条件。"
      color: Theme.muted
      font.pixelSize: 14
    }
  }
}
