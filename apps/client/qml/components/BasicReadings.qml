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
      SampleValue { caption: "裁判报文连接"; reading: root.robot.connectionText }
      SampleValue { caption: "在场状态"; reading: root.robot.fieldText }
      SampleValue { caption: "存活状态"; reading: root.robot.aliveText }
      SampleValue { caption: "类型原值"; reading: root.robot.robotType }
      SampleValue { caption: "等级"; reading: root.robot.level }
      SampleValue { caption: "发射机构性能"; reading: root.robot.shooterText }
      SampleValue { caption: "底盘性能"; reading: root.robot.chassisText }
      SampleValue { caption: "血量上限"; reading: root.robot.maxHealth; unit: " 点" }
      SampleValue { caption: "热量上限"; reading: root.robot.maxHeat }
      SampleValue { caption: "每秒冷却"; reading: root.robot.cooldownText }
      SampleValue { caption: "最大功率"; reading: root.robot.maxPowerWatts; unit: " W" }
      SampleValue { caption: "最大缓冲能量"; reading: root.robot.maxBufferEnergyJoules; unit: " J" }
      SampleValue { caption: "最大底盘能量（原值）"; reading: root.robot.maxChassisEnergy }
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
      SampleValue { caption: "当前血量"; reading: root.sample.currentHealth; unit: " 点"; objectName: "health" }
      SampleValue { caption: "当前热量"; reading: root.sample.currentHeatText }
      SampleValue { caption: "上次弹丸射速"; reading: root.sample.lastFireRateText }
      SampleValue { caption: "当前缓冲能量"; reading: root.sample.currentBufferEnergyJoules; unit: " J" }
      SampleValue { caption: "当前经验"; reading: root.sample.currentExperience }
      SampleValue { caption: "距下一级仍需"; reading: root.sample.experienceForUpgrade }
      SampleValue { caption: "累计发弹"; reading: root.sample.totalProjectilesFired; unit: " 发" }
      SampleValue { caption: "剩余允许发弹量"; reading: root.sample.remainingAmmo; unit: " 发" }
      SampleValue { caption: "已脱战"; reading: root.sample.isOutOfCombat }
      SampleValue { caption: "脱战倒计时"; reading: root.sample.outOfCombatCountdownSec; unit: " 秒" }
      SampleValue { caption: "可远程回血"; reading: root.sample.canRemoteHeal }
      SampleValue { caption: "可远程补弹"; reading: root.sample.canRemoteAmmo }
      TaskText {
        objectName: "groundHeat"
        text: root.viewModel.groundHeatText
        visible: !!text
        color: root.sample.heatAboveLimit ? Theme.amber : Theme.muted
        font.pixelSize: 14
      }
    }
  }

  // 仅订阅长度摘要。逐帧复制队内字节既无展示用途，也不应写入读数。
  RowLayout {
    Layout.columnSpan: root.columns
    Layout.fillWidth: true
    Layout.leftMargin: 15
    Layout.rightMargin: 15
    spacing: 12
    TaskText {
      Layout.fillWidth: false
      text: "自定义下行"
      font.bold: true
    }
    TaskText {
      text: "CustomByteBlock"
      color: Theme.muted
      font.pixelSize: 14
    }
    TaskText {
      objectName: "customByteSummary"
      text: root.matched ? root.viewModel.customByteSummary : "等待本机身份"
      horizontalAlignment: Text.AlignRight
      font.bold: true
    }
  }
}
