import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

GridLayout {
  id: root
  required property ClientViewModel viewModel
  readonly property var robot: viewModel.staticReading
  readonly property var sample: viewModel.dynamicReading
  readonly property bool matched: viewModel.sessionReading.identityReady === true
  readonly property bool current: matched && sample.currentLife === true
  Layout.fillWidth: true
  columns: width >= 900 ? 2 : 1
  uniformCellWidths: true
  columnSpacing: 18
  rowSpacing: 12

  component Datum: TaskValue {
    required property var reading
    property string unit: ""
    value: reading === undefined ? "未提供" : typeof reading === "boolean" ? (reading ? "是" : "否")
           : String(reading) + unit
    ink: reading === undefined ? Theme.muted : Theme.white
  }

  ReadingGroup {
    heading: "本机静态状态"
    summary: root.matched ? root.viewModel.robotIdentityText : "身份待核"
    summaryColor: root.matched ? Theme.aqua : Theme.amber
    summaryId: "identityValue"
    TaskText {
      visible: !root.matched
      text: root.viewModel.staticSummary
      color: Theme.amber
    }
    ColumnLayout {
      visible: root.matched
      objectName: "staticSummary"
      Accessible.id: objectName
      Accessible.name: root.viewModel.staticSummary
      Layout.fillWidth: true
      spacing: 7
      Datum { caption: "裁判报文连接"; reading: root.robot.connectionText }
      Datum { caption: "在场状态"; reading: root.robot.fieldText }
      Datum { caption: "存活状态"; reading: root.robot.aliveText }
      Datum { caption: "类型原值"; reading: root.robot.robotType }
      Datum { caption: "等级"; reading: root.robot.level }
      Datum { caption: "发射机构性能"; reading: root.robot.shooterText }
      Datum { caption: "底盘性能"; reading: root.robot.chassisText }
      Datum { caption: "血量上限"; reading: root.robot.maxHealth; unit: " 点" }
      Datum { caption: "热量上限"; reading: root.robot.maxHeat }
      Datum { caption: "每秒冷却"; reading: root.robot.cooldownText }
      Datum { caption: "最大功率"; reading: root.robot.maxPowerWatts; unit: " W" }
      Datum { caption: "最大缓冲能量"; reading: root.robot.maxBufferEnergyJoules; unit: " J" }
      Datum { caption: "最大底盘能量（原值）"; reading: root.robot.maxChassisEnergy }
    }
  }

  ReadingGroup {
    heading: "本次存活动态状态"
    summary: root.current ? root.viewModel.dynamicStatusText : root.sample.stale ? "已过期" : "等待同步"
    summaryColor: root.current ? Theme.aqua : Theme.amber
    TaskText {
      visible: !root.current
      text: !root.matched ? "等待本机身份匹配。"
            : root.robot.reportsDeath ? "本机已战亡，等待复活后的新数据。"
            : "等待本次存活的有效动态报文。"
      color: Theme.muted
    }
    ColumnLayout {
      visible: root.current
      objectName: "dynamicSummary"
      Accessible.id: objectName
      Accessible.name: root.current ? root.viewModel.dynamicSummary : ""
      Layout.fillWidth: true
      spacing: 7
      Datum { caption: "当前血量"; reading: root.sample.currentHealth; unit: " 点"; objectName: "health" }
      Datum { caption: "当前热量"; reading: root.sample.currentHeatText }
      Datum { caption: "上次弹丸射速"; reading: root.sample.lastFireRateText }
      Datum { caption: "当前缓冲能量"; reading: root.sample.currentBufferEnergyJoules; unit: " J" }
      Datum { caption: "当前经验"; reading: root.sample.currentExperience }
      Datum { caption: "距下一级仍需"; reading: root.sample.experienceForUpgrade }
      Datum { caption: "累计发弹"; reading: root.sample.totalProjectilesFired; unit: " 发" }
      Datum { caption: "剩余允许发弹量"; reading: root.sample.remainingAmmo; unit: " 发" }
      Datum { caption: "已脱战"; reading: root.sample.isOutOfCombat }
      Datum { caption: "脱战倒计时"; reading: root.sample.outOfCombatCountdownSec; unit: " 秒" }
      Datum { caption: "可远程回血"; reading: root.sample.canRemoteHeal }
      Datum { caption: "可远程补弹"; reading: root.sample.canRemoteAmmo }
      TaskText {
        objectName: "groundHeat"
        text: root.viewModel.groundHeatText
        visible: !!text
        color: root.sample.heatAboveLimit ? Theme.amber : Theme.muted
        font.pixelSize: 14
      }
    }
  }
}
