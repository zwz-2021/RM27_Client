import QtQuick
import "Theme.js" as Theme

Rectangle {
  id: root
  required property var sample
  required property var maxHeat
  readonly property bool current: sample.currentLife === true
  readonly property string missing: sample.stale ? "已过期" : current ? "未提供" : "等待同步"
  readonly property bool above: current && sample.heatAboveLimit === true
  readonly property string ammo: current && sample.remainingAmmo !== undefined
                                ? sample.remainingAmmo + " 发" : missing
  readonly property string heat: (current ? sample.currentHeatText ?? missing : missing)
                                  + " / " + (maxHeat ?? "未提供")
  width: Math.max(98, Math.min(206, Math.max(heat.length, ammo.length) * 9 + 14))
  height: 116

  gradient: Gradient {
    orientation: Gradient.Horizontal
    GradientStop { position: 0; color: "#0011161e" }
    GradientStop { position: 0.72; color: "#6912191d" }
    GradientStop { position: 1; color: "#8012191d" }
  }
  component Caption: HudText {
    width: root.width
    height: 20
    numeric: false
    font.pixelSize: 13
    font.bold: false
  }
  component Value: HudText {
    x: 4
    width: root.width - 8
    height: 27
    font.pixelSize: 20
  }
  Caption {
    y: 8
    text: "允许发弹量"
  }
  Value {
    objectName: "hudRemainingAmmo"
    y: 28
    text: root.ammo
    Accessible.name: "本机剩余允许发弹量 " + text
  }
  Caption {
    y: 59
    text: root.above ? "热量 / 上限 ↑" : "热量 / 上限"
    color: root.above ? Theme.amber : Theme.white
  }
  Value {
    objectName: "hudHeat"
    y: 79
    text: root.heat
    color: root.above ? Theme.amber : Theme.white
    Accessible.name: "当前热量与上限 " + text + (root.above ? "，超上限" : "")
  }
}
