import QtQuick
import RM27.Client 1.0
import "Theme.js" as Theme

Column {
  id: root
  required property ClientViewModel viewModel
  required property real maxLineWidth
  required property bool dead
  readonly property var respawn: viewModel.respawnReading
  readonly property var rune: viewModel.runeReading
  readonly property var buffs: viewModel.buffRows
  readonly property var priorityBuff: selectBuff(buffs)
  spacing: 5

  function selectBuff(rows) {
    // 不重排明细，只挑新鲜且预计最先到期的一条。没有正秒数时展示原始状态。
    let first
    let soonest
    for (const row of rows) {
      if (row.stale)
        continue
      if (!first)
        first = row
      if (row.estimatedSeconds > 0 && (!soonest || row.estimatedSeconds < soonest.estimatedSeconds))
        soonest = row
    }
    return soonest ?? first
  }

  function buffText() {
    if (!buffs.length)
      return ""
    const row = priorityBuff
    if (!row)
      return "增益　" + buffs.length + " 项同步超时"
    let time = row.reportedSeconds === undefined ? "剩余未提供" : "上报 " + row.reportedSeconds + " 秒"
    if (row.estimatedSeconds !== undefined)
      time = row.estimatedSeconds === 0 ? "估计已到期 · 待同步" : "估计剩余 " + row.estimatedSeconds + " 秒"
    const count = buffs.length > 1 ? "　共 " + buffs.length + " 项记录" : ""
    return row.label + " " + row.level + "　·　" + time + count
  }

  function qualification(value) {
    return value === undefined ? "未提供" : value ? "有" : "无"
  }

  function respawnText() {
    if (!respawn.available)
      return respawn.stale ? "复活资格已过期" : "复活资格等待同步"
    const coins = respawn.goldCostForRespawn
    return "免费资格 " + qualification(respawn.canFreeRespawn)
           + "　·　付费资格 " + qualification(respawn.canPayForRespawn)
           + "　·　" + (coins === undefined ? "费用未提供" : coins + " 金币")
  }

  function runeText() {
    if (!rune.available)
      return rune.stale ? "能量机关　已过期" : "能量机关　等待同步"
    const parts = [rune.sizeKnown ? rune.status : "机关　" + rune.status]
    if (rune.armCount === undefined || rune.invalidArms)
      parts.push("灯臂 " + rune.arms)
    else
      parts.push("已激活 " + rune.armCount + " 臂")
    if (rune.scoreApplicable)
      parts.push((rune.validScore ? "平均 " : "") + rune.average)
    return parts.join("　·　")
  }

  component Strip: Rectangle {
    id: strip
    required property string summary
    property bool attention: false
    Accessible.id: objectName
    Accessible.role: Accessible.StaticText
    Accessible.name: summary
    width: Math.min(root.maxLineWidth, label.implicitWidth + 24)
    height: 29
    color: "#a8071416"

    Rectangle {
      width: 2
      height: strip.height
      color: strip.attention ? Theme.amber : Theme.aqua
    }
    HudText {
      id: label
      x: 12
      width: strip.width - 22
      height: strip.height
      numeric: false
      text: strip.summary
      color: strip.attention ? Theme.amber : "#e6ffff"
      horizontalAlignment: Text.AlignLeft
      elide: Text.ElideRight
    }
  }
  Strip {
    objectName: "hudBuff"
    visible: !root.dead && root.buffs.length > 0
    attention: !root.priorityBuff || root.priorityBuff.levelValue < 0
               || root.priorityBuff.estimatedSeconds === 0
    summary: root.buffText()
  }
  Strip {
    objectName: "hudRune"
    visible: !root.dead
    attention: root.rune.stale === true || root.rune.invalidArms === true
    summary: root.runeText()
  }
  Strip {
    objectName: "infantryRespawnEligibility"
    visible: root.dead
    attention: root.respawn.stale === true
    summary: root.respawnText()
  }
  Strip {
    objectName: "infantryRespawnGuidance"
    visible: root.dead
    attention: true
    summary: root.respawn.isPendingRespawn === true ? "待复活　·　请在官方端操作"
             : root.respawn.isPendingRespawn === false ? "非待复活状态　·　请核对官方端"
             : "待复活状态未知　·　请核对官方端"
  }
}
