import QtQuick
import RM27.Client 1.0
import "Theme.js" as Theme

Column {
  id: root
  required property ClientViewModel viewModel
  required property real maxLineWidth
  readonly property var rune: viewModel.runeReading
  spacing: 5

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
    objectName: "hudRune"
    attention: root.rune.stale === true || root.rune.invalidArms === true
    summary: root.runeText()
  }
}
