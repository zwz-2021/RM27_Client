import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "../components"
import "../components/Theme.js" as Theme

Item {
  id: root
  required property ClientViewModel viewModel
  required property QtObject simulationVideo
  required property QtObject controller
  required property int footerHeight
  required property string identityText
  readonly property alias indicators: devices
  readonly property bool taskOpen: !!heavyLayer.item?.opened || !!fieldLoader.item?.taskOpen
  signal showDetails()
  signal showController()
  readonly property real hudScale: Math.min(1.6, Math.max(0.84, Math.min(width / 1280, height / 720)))
  readonly property int topHeight: Math.ceil(clockPlate.height * hudScale)

  readonly property bool commander: viewModel.commanderSeat
  property bool mapExpanded: false
  readonly property bool canBrowse: visible && enabled && viewModel.infantrySeat
                                    && viewModel.sessionReading.identityReady === true
  onCanBrowseChanged: {
    if (!canBrowse)
      mapExpanded = false
  }
  onMapExpandedChanged: sideMessages.close()
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.mapExpanded = false }
  }
  Shortcut {
    sequence: "M"
    autoRepeat: false
    enabled: root.canBrowse && !fieldLoader.item?.radarOpen
    onActivated: root.mapExpanded = !root.mapExpanded
  }

  // 工作台生命周期内只有这一处绑定播放端，开关运行信息不改变视频的接收和解码。
  Loader {
    id: videoLayer
    // 指挥席只在右栏安放这个播放控件，沿用同一接收端和帧失效判断。
    parent: root.commander ? (fieldLoader.item?.videoMount ?? root) : root
    anchors.fill: parent
    visible: !root.commander || (parent !== root && item?.showingFrame === true)
    active: root.simulationVideo !== null && root.viewModel.videoReception
    sourceComponent: SimulationVideoPreview {
      simulationVideo: root.simulationVideo
      trusted: root.viewModel.sessionReading.identityReady === true
      roundNumber: root.viewModel.gameReading.currentRound ?? -1
      sourceLabel: (root.viewModel.commanderSeat ? "指挥席收到的图传 · " : "")
                   + root.simulationVideo.sourceLabel
    }
  }

  Loader {
    anchors.fill: parent
    active: root.mapExpanded || root.commander
    sourceComponent: Rectangle {
      color: "#08090d"
      Image {
        anchors.fill: parent
        source: "qrc:/RM27/Client/images/lobby.png"
        fillMode: Image.PreserveAspectCrop
        clip: true
        opacity: 0.35
      }
    }
  }
  Rectangle {
    width: parent.width
    height: root.topHeight + 28
    gradient: Gradient {
      GradientStop { position: 0; color: "#94000000" }
      GradientStop { position: 0.52; color: "#53000000" }
      GradientStop { position: 1; color: "transparent" }
    }
  }
  Item {
    anchors.horizontalCenter: parent.horizontalCenter
    width: Math.min(1280, root.width / root.hudScale)
    height: clockPlate.height
    scale: root.hudScale
    transformOrigin: Item.Top

    MatchClock {
      id: clockPlate
      anchors.horizontalCenter: parent.horizontalCenter
      viewModel: root.viewModel
    }
    Repeater {
      model: 2
      delegate: MatchWing {
        required property int index
        blue: index === 1
        units: root.viewModel.unitsReading
        width: parent.width / 2 - 105
        x: blue ? parent.width - width : 0
      }
    }
  }

  Item {
    anchors.fill: parent
    visible: !root.mapExpanded && !root.commander
    LocalVitals {
      id: vitals
      x: Math.round(25 * root.hudScale)
      anchors.bottom: parent.bottom
      anchors.bottomMargin: Math.max(root.footerHeight + 4, Math.round(57 * root.hudScale))
      transformOrigin: Item.BottomLeft
      scale: root.hudScale
      viewModel: root.viewModel
    }
    InfantryIndicators {
      id: infantryInfo
      dead: vitals.dead
      visible: root.viewModel.infantrySeat && vitals.visible
               && (!sideMessages.opened || y > sideMessages.y + sideMessages.height)
      x: Math.round(31 * root.hudScale)
      y: root.height - vitals.anchors.bottomMargin - (vitals.height + 12 + height) * scale
      transformOrigin: Item.TopLeft
      scale: root.hudScale
      maxLineWidth: Math.min(460, (root.width * 0.5 - x - 8) / scale)
      viewModel: root.viewModel
    }
    AmmoReadout {
      visible: root.viewModel.infantrySeat && vitals.visible && !vitals.dead
      x: Math.min(root.width - width * scale - 12, root.width / 2 + 252 * scale)
      y: root.height / 2 - 52 * scale
      transformOrigin: Item.TopLeft
      scale: root.hudScale
      sample: vitals.sample
      maxHeat: vitals.robot.maxHeat
    }
    Loader {
      id: miniMap
      active: root.canBrowse && !root.mapExpanded
      width: Math.min(Math.floor(root.width * 0.36), Math.round(268 * root.hudScale))
      height: Math.round(144 * width / 268)
      anchors.right: parent.right
      anchors.rightMargin: Math.round(36 * root.hudScale)
      anchors.bottom: parent.bottom
      anchors.bottomMargin: Math.max(root.footerHeight + 22, Math.round(58 * root.hudScale))
      sourceComponent: Item {
        Rectangle {
          anchors.fill: parent
          anchors.margins: -1
          color: "#e00d1215"
          border.color: "#9096a8a9"
        }
        FieldBoard {
          id: mini
          viewModel: root.viewModel
          miniature: true
        }
        AbstractButton {
          objectName: "expandInfantryMap"
          Accessible.id: objectName
          Accessible.name: "展开只读地图"
          anchors.fill: parent
          hoverEnabled: true
          background: Rectangle {
            color: "transparent"
            border.color: parent.visualFocus ? Theme.white : Theme.aqua
            border.width: parent.visualFocus ? 2 : 1
            visible: parent.hovered || parent.visualFocus
          }
          onClicked: root.mapExpanded = true
        }
        Text {
          anchors.top: parent.bottom
          anchors.right: parent.right
          anchors.topMargin: 2
          visible: mini.ready
          text: "M   只读地图 · 示意"
          color: Theme.white
          style: Text.Outline
          styleColor: "#061116"
          font.family: Theme.bodyFont
          font.pixelSize: 13
        }
      }
    }
    SideMessages {
      id: sideMessages
      visible: !root.viewModel.commanderSeat && !heavyLayer.item?.opened
      x: Math.round(10 * root.hudScale)
      y: Math.round(root.height * 0.57 - height / 2)
      hudScale: Math.max(0.92, root.hudScale)
      viewModel: root.viewModel
      identityText: root.identityText
      linkText: devices.linkText
      videoText: devices.videoText
    }
  }
  Loader {
    id: fieldLoader
    active: root.mapExpanded || root.commander
    x: Math.round(20 * root.hudScale)
    y: root.topHeight + Math.round(9 * root.hudScale)
    width: parent.width - 2 * x
    height: parent.height - y - root.footerHeight - 1
    sourceComponent: TacticalMap {
      video: videoLayer.item
      hudScale: root.hudScale
      viewModel: root.viewModel
      onCollapse: root.mapExpanded = false
    }
  }
  Loader {
    id: heavyLayer
    anchors.fill: parent
    // 步兵会话不创建任何重装控件和快捷键。打开运行信息即回收本次草稿。
    active: root.visible && root.enabled && root.viewModel.heavySeat
    sourceComponent: HeavyTasks {
      viewModel: root.viewModel
      hudScale: root.hudScale
      topInset: root.topHeight
      bottomInset: root.footerHeight
    }
  }
  DeviceStrip {
    id: devices
    anchors.top: parent.top
    anchors.right: parent.right
    anchors.rightMargin: 5
    hudScale: root.hudScale
    controller: root.controller
    onShowController: root.showController()
    video: videoLayer.item
    viewModel: root.viewModel
    onShowDetails: root.showDetails()
  }

  PenaltyNotice {
    id: penalty
    anchors.horizontalCenter: parent.horizontalCenter
    y: root.topHeight + 12
    width: Math.min(implicitWidth, root.width - 48)
    enabled: !notice.visible && !root.mapExpanded
    viewModel: root.viewModel
  }
  MatchEvent {
    viewModel: root.viewModel
    parent: root.commander ? (fieldLoader.item?.eventMount ?? root) : root
    singleLine: root.commander
    hudScale: root.commander ? 1 : root.hudScale
    x: root.commander ? 0 : Math.round(20 * root.hudScale)
    y: root.commander ? Math.round((parent.height - height) / 2) : root.topHeight + 12
    maxWidth: root.commander ? parent.width : Math.min(440 * hudScale, root.width * 0.4)
    enabled: !root.mapExpanded && !sideMessages.opened && !notice.visible && !penalty.visible
  }
  Label {
    id: notice
    objectName: "sessionNotices"
    Accessible.id: objectName
    readonly property string videoWarning: root.commander ? "" : videoLayer.item?.warning ?? ""
    readonly property var important: root.viewModel.sessionNotices.filter(row =>
                                     row.warning && row.key !== "paused" && row.key !== "game" && row.key !== "penalty"
                                     && !(row.key === "respawn" && vitals.dead
                                          && (infantryInfo.visible || heavyLayer.item?.canRespawn === true)))
    anchors.horizontalCenter: parent.horizontalCenter
    y: root.topHeight + 12
    visible: text.length > 0
    width: Math.min(implicitWidth, root.width - 60)
    text: root.viewModel.startupError ? "启动异常 · 按 P 查看原因"
          : devices.stopped ? "数据源已停止 · 按 P 重新启动"
          : important.length ? important[0].text
          : videoWarning.length ? videoWarning
          : root.viewModel.logWriteError ? "日志已停写 · 按 P 查看原因" : ""
    padding: 8
    leftPadding: 15
    rightPadding: 15
    color: Theme.amber
    font.pixelSize: 16
    font.family: Theme.bodyFont
    font.bold: true
    horizontalAlignment: Text.AlignHCenter
    wrapMode: Text.Wrap
    background: Rectangle { color: "#eb282319"; border.color: "#d8b165"; radius: 3 }
  }
}
