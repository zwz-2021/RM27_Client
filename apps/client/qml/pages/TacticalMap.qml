import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0
import "../components"
import "../components/Theme.js" as Theme

Item {
  id: root
  required property ClientViewModel viewModel
  required property real hudScale
  required property bool alerting
  readonly property int gap: Math.round(Math.max(8, Math.min(16 * hudScale, width * 0.014)))
  readonly property bool compact: width < 970
  property QtObject video: null
  readonly property bool commander: viewModel.commanderSeat
  readonly property alias eventMount: eventSpace
  readonly property Item videoMount: commandSide.item?.videoMount ?? null
  readonly property string owner: commander ? "己方哨兵 " + (viewModel.draftField.sentryId ?? "—")
                                           : "本机 " + viewModel.configuredRobotId
  property var picked: null
  readonly property bool drafting: commandSide.item?.editingMark ?? false
  readonly property var focusPoint: drafting ? commandSide.item?.draftPoint ?? null : picked
  onDraftingChanged: picked = null
  readonly property bool radarOpen: radar.visible
  readonly property bool taskOpen: radarOpen || !!commandSide.item?.busy || !!commandSide.item?.popupOpen
  signal collapse()

  onEnabledChanged: if (!enabled) picked = null
  onVisibleChanged: if (!visible) picked = null
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.picked = null }
  }

  FieldRadar {
    id: radar
    rows: root.viewModel.fieldRadar
    receiver: board.ready ? (board.blue ? "蓝方" : "红方") + " · ID " + root.viewModel.configuredRobotId : ""
    connection: root.viewModel.connectionText
  }

  Shortcut {
    sequence: "Esc"
    autoRepeat: false
    enabled: root.visible && root.enabled && !root.radarOpen && !commandSide.item?.popupOpen
             && (!root.commander || root.picked != null || !!commandSide.item?.busy)
    onActivated: {
      if (commandSide.item?.busy)
        commandSide.item.close()
      else if (root.picked != null)
        root.picked = null
      else if (!root.commander)
        root.collapse()
    }
  }

  Rectangle {
    id: fieldPanel
    anchors.left: parent.left
    anchors.right: side.left
    anchors.rightMargin: root.gap
    height: parent.height
    color: "#ea131517"
    border.color: Theme.rule
    radius: 3
    readonly property int inset: root.compact ? 8 : Math.round(14 * root.hudScale)
    RowLayout {
      x: fieldPanel.inset
      y: 5
      height: 32
      width: parent.width - 2 * x
      spacing: 12
      MapText {
        text: fieldPanel.width < 510 ? "地图" : "场地地图"
        font.pixelSize: 17
        font.bold: true
      }
      MapText {
        visible: !root.alerting || fieldPanel.width >= 700
        Layout.fillWidth: true
        color: Theme.muted
        font.pixelSize: 14
        elide: Text.ElideRight
        wrapMode: Text.NoWrap
        text: !board.ready ? "等待身份"
              : (board.blue ? "蓝方 · 原点右上" : "红方 · 原点左下")
                + (fieldPanel.width < 610 ? "" : "     28 × 15 m  示意图")
      }
      // 先收起可选说明，保留场地图名和点选按钮。提示与短事件共用空位。
      Item {
        id: eventSpace
        visible: root.commander || root.alerting
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: root.alerting ? 460 : root.compact ? 124 : 430
        Layout.preferredHeight: 32
        clip: true
      }
      GlassButton {
        objectName: "collapseInfantryMap"
        visible: !root.commander
        text: root.compact ? "M  收回" : "M   收回小地图"
        Layout.preferredHeight: 30
        leftPadding: 12
        rightPadding: 12
        font.pixelSize: 14
        onClicked: root.collapse()
      }
      GlassButton {
        objectName: "clearMapPick"
        visible: root.commander && (!root.drafting || !!commandSide.item?.picking)
        enabled: !!root.focusPoint
        Layout.preferredHeight: 29
        text: root.drafting ? "清除坐标" : "清除点选"
        font.pixelSize: 14
        onClicked: {
          if (root.drafting)
            commandSide.item.pick(null)
          else
            root.picked = null
        }
      }
    }
    Item {
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.margins: fieldPanel.inset
      y: 41
      height: Math.max(0, parent.height - y - 27)
      FieldBoard {
        id: board
        viewModel: root.viewModel
        radarRows: radar.showMap ? radar.plottable : []
        picked: root.focusPoint
        drafting: root.drafting
        draftGlyph: commandSide.item?.draftGlyph ?? ""
        onPointSelected: metres => {
          if (root.drafting) {
            if (metres != null)
              commandSide.item.pick(metres)
          } else {
            root.picked = metres
          }
        }
      }
    }
    RowLayout {
      x: fieldPanel.inset
      anchors.bottom: parent.bottom
      width: parent.width - 2 * x
      height: 27
      spacing: root.compact ? 8 : 14
      MapText {
        text: "▲ " + root.owner
        color: board.blue ? Theme.blue : Theme.red
        font.pixelSize: 14
        visible: board.ready
      }
      MapText { text: "◆ 实收标记"; font.pixelSize: 14; color: Theme.amber; visible: fieldPanel.width > 480 }
      MapText { text: "━ 路径"; font.pixelSize: 14; color: Theme.aqua; visible: !root.commander && fieldPanel.width > 570 }
      MapText {
        visible: fieldPanel.width > 675 && (!root.drafting || !!commandSide.item?.picking)
        text: root.drafting ? "◇ 本地草稿" : "◇ 本地点选"
        font.pixelSize: 14
      }
      MapText {
        objectName: "localMapPoint"
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignRight
        font.bold: true
        font.pixelSize: 15
        wrapMode: Text.NoWrap
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: 12
        text: !board.ready ? ""
              : root.drafting && !commandSide.item?.picking ? commandSide.item.targetHint
              : !root.focusPoint ? (root.drafting ? "点图填写坐标" : "点图查看坐标")
              : (root.drafting ? "未发送   " : "本地查看   ")
                + root.focusPoint.x.toFixed(2) + ",  " + root.focusPoint.y.toFixed(2) + " m"
      }
    }
  }

  GlassPanel {
    id: side
    anchors.right: parent.right
    width: Math.round(Math.max(215, Math.min(300 * root.hudScale, root.width * 0.30)))
    height: parent.height
    Loader {
      id: commandSide
      active: root.commander
      anchors.fill: parent
      anchors.margins: root.compact ? 10 : Math.round(18 * root.hudScale)
      sourceComponent: CommanderDesk {
        viewModel: root.viewModel
        video: root.video
      }
    }
    InfantryMapInfo {
      visible: !root.commander
      anchors.fill: parent
      anchors.margins: root.compact ? 10 : Math.round(18 * root.hudScale)
      radarPanel: radar
      viewModel: root.viewModel
    }
  }
}
