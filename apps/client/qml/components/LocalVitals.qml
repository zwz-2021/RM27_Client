import QtQuick
import RM27.Client 1.0
import "Theme.js" as Theme

Item {
  id: root
  required property ClientViewModel viewModel
  readonly property var session: viewModel.sessionReading
  readonly property var robot: viewModel.staticReading
  readonly property var sample: viewModel.dynamicReading
  readonly property var respawn: viewModel.respawnReading
  readonly property bool infantry: viewModel.infantrySeat
  readonly property bool dead: robot.reportsDeath === true
  readonly property bool current: sample.currentLife === true && session.identityReady === true
  readonly property string art: "../images/" + (session.team ?? "red") + "-"
  readonly property string pending: sample.stale ? "已过期" : "等待同步"
  readonly property var health: current ? sample.currentHealth : undefined
  readonly property var energy: current ? sample.currentBufferEnergyJoules : undefined
  readonly property var heat: current ? sample.currentHeat : undefined
  readonly property var permission: !infantry
      ? viewModel.moduleRows.find(row => row.field === "modular_42mm") : undefined
  width: 334
  height: 96
  visible: !viewModel.commanderSeat && session.identityReady === true

  function fraction(value, maximum) {
    if (value === undefined || !(maximum > 0))
      return 0
    // 超上限时只限制图形宽度，真实读数保留。
    return Math.min(1, Math.max(0, value / maximum))
  }

  function titleText() {
    if (dead) {
      if (respawn.stale)
        return "战亡　·　复活进度已过期"
      if (!respawn.available)
        return "战亡　·　等待复活同步"
      return "战亡　·　复活进度 " + (respawn.currentRespawnProgress ?? "—")
             + " / " + (respawn.totalRespawnProgress ?? "—")
    }
    const level = "等级 " + (robot.level ?? "未提供")
    if (!robot.reportsAlive)
      return session.target + "　·　存活状态待核"
    return infantry ? session.target + "　·　" + level
                    : level + "　·　42 mm " + (permission?.text ?? "安装权限待核")
  }

  HudText {
    objectName: "hudRobotLevel"
    x: 97
    y: 21
    width: 237
    height: 24
    horizontalAlignment: Text.AlignLeft
    numeric: false
    color: root.dead ? Theme.amber : Theme.white
    text: root.titleText()
  }
  Image {
    id: life
    x: 68
    y: 44
    width: 255
    height: 29
    source: root.art + "life.png"
    mipmap: true
    Item {
      height: parent.height
      width: life.width * root.fraction(root.health, root.robot.maxHealth)
      clip: true
      Image {
        source: root.art + "hp.png"
        width: life.width
        height: life.height
        mipmap: true
      }
    }
    HudText {
      objectName: "hudRobotHealth"
      anchors.centerIn: parent
      width: 204
      height: parent.height
      // 读条满不代表复活。只有静态确认后才恢复本次存活读数。
      text: root.dead ? (root.viewModel.respawnProgressRatio >= 1 ? "读条已满 · 等待确认" : "战亡")
            : (root.health ?? (root.current ? "未提供" : root.pending))
            + " / " + (root.robot.maxHealth ?? "未提供")
      font.pixelSize: 18
      color: root.dead ? Theme.amber : Theme.white
      Accessible.name: "本机血量 " + text
    }
  }

  component Track: Rectangle {
    id: track
    required property real ratio
    property bool thermal: false
    x: 76
    width: thermal ? 192 : 186
    height: 6
    color: "#d00e2836"
    border.width: 1
    border.color: "#72c0f8ff"
    transform: Shear { origin.y: 3; xFactor: -0.55 }
    Rectangle {
      height: track.height
      width: track.width * track.ratio
      gradient: Gradient {
        GradientStop { position: 0; color: track.thermal ? "#ffd365" : "#aff6ff" }
        GradientStop { position: 1; color: track.thermal ? "#fe8048" : "#148bb8" }
      }
    }
  }
  Track {
    y: 77
    visible: root.current && root.energy !== undefined && root.robot.maxBufferEnergyJoules > 0
    ratio: root.fraction(root.energy, root.robot.maxBufferEnergyJoules)
  }
  Track {
    y: 86
    thermal: true
    visible: root.infantry && root.current && root.heat !== undefined && root.robot.maxHeat > 0
    ratio: root.fraction(root.heat, root.robot.maxHeat)
  }
  HudText {
    objectName: "hudBufferEnergy"
    visible: !root.dead
    x: 271
    y: 74
    width: 63
    height: 22
    text: root.energy === undefined ? (root.current ? "未提供" : root.pending) : root.energy + " J"
    color: "#c7f6ff"
    font.pixelSize: 15
    Accessible.name: "缓冲能量 " + text
  }
  Image {
    x: 0
    y: 2
    width: 102
    height: 91
    source: root.art + (root.infantry ? "portrait.png" : "empty.png")
    fillMode: Image.PreserveAspectFit
    horizontalAlignment: Image.AlignLeft
    mipmap: true
    HudText {
      visible: !root.infantry && photo.sourceSize.width <= 1
      width: 91
      y: 9
      height: 42
      font.pixelSize: 31
      text: root.robot.robotId ?? ""
    }
    HudText {
      visible: !root.infantry && photo.sourceSize.width <= 1
      width: 91
      y: 50
      height: 23
      numeric: false
      font.letterSpacing: 3
      text: "重装"
    }
    Image {
      id: photo
      // 队员替换共享重装素材后，同选机页一样显示完整照片。
      x: 8
      y: 12
      width: 76
      height: 62
      visible: !root.infantry
      source: "../images/heavy.png"
      fillMode: Image.PreserveAspectFit
      mipmap: true
    }
  }
}
