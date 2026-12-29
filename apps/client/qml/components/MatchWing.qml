import QtQuick
import "Theme.js" as Theme

Item {
  id: root
  required property bool blue
  required property var units
  readonly property bool compact: width < 490
  readonly property string side: blue ? "蓝方" : "红方"
  readonly property string prefix: blue ? "blue" : "red"
  readonly property string art: "../images/" + prefix + "-"
  readonly property var health: units.alliedBlue === undefined ? undefined
                                : blue === units.alliedBlue ? units.baseHealth : units.enemyBaseHealth
  readonly property var post: blue ? units.blueOutpostHealth : units.redOutpostHealth
  readonly property string absent: units.stale ? "已过期" : units.available ? "未提供" : "等待同步"
  readonly property real fraction: units.baseFullHealth > 0 && health <= units.baseFullHealth
                                  ? health / units.baseFullHealth : 0
  height: 122

  // 只对称布局。图片自带阵营朝向，前哨与所有文字保持正读。
  function fromOuter(offset, size) {
    return blue ? width - size - offset : offset
  }

  Rectangle {
    x: root.fromOuter(root.compact ? 6 : root.width - 458, width)
    y: 25
    width: 35
    height: width
    radius: width / 2
    visible: !root.compact || root.width >= 340
    color: "#af1b2126"
    border.color: "#60d1e3e8"
    border.width: 2
    Rectangle {
      anchors.centerIn: parent
      width: 26
      height: width
      radius: width / 2
      color: "transparent"
      border.color: "#50ffffff"
    }
    Image {
      anchors.centerIn: parent
      width: 23
      height: 26
      fillMode: Image.PreserveAspectFit
      source: root.art + "post.png"
      mipmap: true
    }
  }
  Item {
    id: postLabel
    readonly property real margin: root.compact ? (root.width < 340 ? 6 : 47) : root.width - 415
    x: root.fromOuter(margin, width)
    y: 24
    width: 83
    height: 36
    Rectangle {
      x: 10
      width: 63
      height: parent.height
      transform: Shear { origin.y: 18; xFactor: root.blue ? -0.52 : 0.52 }
      gradient: Gradient {
        GradientStop { position: 0; color: "#78eafcff" }
        GradientStop { position: 0.05; color: "#a91b2024" }
        GradientStop { position: 0.5; color: "#bd0a0e11" }
        GradientStop { position: 0.51; color: "#70bbcbcd" }
        GradientStop { position: 1; color: "#dc090e10" }
      }
    }
    HudText {
      x: root.blue ? 11 : 0
      width: 72
      height: 18
      text: "前哨站"
      numeric: false
      font.italic: true
      font.letterSpacing: 1
    }
    HudText {
      objectName: root.prefix + "OutpostHp"
      x: root.blue ? 0 : 11
      y: 18
      width: 72
      height: 18
      font.pixelSize: 14
      text: root.post ?? ""
      Accessible.name: root.side + "前哨站 " + (root.post ?? root.absent)
    }
  }
  Image {
    id: base
    readonly property real margin: postLabel.margin + postLabel.width + 6
    x: root.fromOuter(margin, width)
    y: 34
    width: root.width - margin - (root.compact ? 42 : 34)
    height: 25
    source: root.art + "base.png"
    mipmap: true

    Item {
      x: root.blue ? 0 : base.width - width
      width: base.width * root.fraction
      height: base.height
      clip: true
      Image {
        x: -parent.x
        width: base.width
        height: base.height
        source: root.art + "fill.png"
        mipmap: true
      }
    }
    HudText {
      objectName: root.prefix + "BaseHp"
      x: root.blue ? parent.width - width - 18 : 18
      width: Math.min(100, parent.width - 36)
      height: parent.height
      font.pixelSize: 19
      text: root.health ?? (root.units.available ? "" : root.absent)
      horizontalAlignment: root.blue ? Text.AlignRight : Text.AlignLeft
      Accessible.name: root.side + "基地 " + (root.health ?? root.absent)
    }
  }
  TeamBadge {
    visible: !root.compact
    x: root.fromOuter(root.width - 57, width)
    y: 10
    blue: root.blue
  }

  Repeater {
    model: [1, 3, 4, 7]
    delegate: Image {
      id: unit
      required property int index
      required property int modelData
      readonly property int robotId: modelData + (root.blue ? 100 : 0)
      readonly property var hp: root.units.robotHealth?.find(row => row.robotId === robotId)?.value
      readonly property real pitch: root.compact ? (root.width - 16) / 4 : 111
      width: root.compact ? pitch - 5 : 100
      height: root.compact ? 42 : 36
      x: root.fromOuter(root.width - (root.compact ? 6 : 33) - width - pitch * index, width)
      y: root.compact ? 76 : 82
      source: root.art + "unit.png"
      mipmap: true

      HudText {
        x: root.compact ? 0 : root.blue ? parent.width - 20 : -7
        y: root.compact ? 0 : 12
        width: root.compact ? parent.width : root.blue ? 32 : 23
        height: 21
        text: unit.robotId
        color: root.compact ? (root.blue ? "#9ee7ff" : "#ffbab4") : Theme.white
        font.pixelSize: root.blue ? 15 : 17
        font.italic: true
      }
      HudText {
        objectName: "hudUnitHp" + unit.robotId
        x: root.compact ? 2 : root.blue ? 30 : 32
        y: root.compact ? 18 : 5
        width: root.compact ? parent.width - 4 : 39
        height: 22
        text: unit.hp ?? ""
        color: unit.hp === 0 ? Theme.amber : Theme.white
        Accessible.name: root.side + unit.robotId + " 号血量 " + (unit.hp ?? root.absent)
      }
      Image {
        x: root.blue ? 3 : 71
        y: 4
        width: 26
        height: 23
        visible: !root.compact && unit.modelData !== 1
        source: !visible ? "" : root.art + (unit.modelData === 7 ? "guard.png" : "soldier.png")
        fillMode: Image.PreserveAspectFit
        mipmap: true
      }
      HudText {
        visible: !root.compact && unit.modelData === 1
        x: root.blue ? 2 : 71
        y: 4
        width: 28
        height: 23
        text: "重装"
        font.pixelSize: 11
        numeric: false
      }
    }
  }
}
