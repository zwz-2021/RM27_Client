import QtQuick
import RM27.Client 1.0
import "Theme.js" as Theme

Item {
  id: root
  required property ClientViewModel viewModel
  readonly property var game: viewModel.gameReading
  readonly property var logistics: viewModel.logisticsReading
  readonly property bool paused: game.isPaused === true
  readonly property bool countdown: game.phase === "countdown" && game.stageCountdownSec !== undefined
  readonly property string phase: !game.available ? (game.stale ? "已过期" : "等待同步")
                                  : game.currentStage === undefined ? "未提供" : viewModel.gameText
  readonly property string funds: String(logistics.remainingEconomy ?? (logistics.stale ? "过期" : "—"))
  width: 276
  height: 122 + (settlement.visible ? settlement.height : 0)

  function clockText(seconds) {
    if (seconds === undefined)
      return "--:--"
    // 只格式化当次服务器读数，暂停、负秒和裁判更正都不在本机外推。
    const absolute = Math.abs(seconds)
    const minutes = Math.floor(absolute / 60)
    const remainder = absolute % 60
    return (seconds < 0 ? "−" : "") + (minutes < 10 ? "0" : "") + minutes
           + ":" + (remainder < 10 ? "0" : "") + remainder
  }

  Image {
    width: 276
    height: 71
    source: "../images/clock.png"
    mipmap: true
  }
  HudText {
    objectName: "hudRound"
    anchors.horizontalCenter: parent.horizontalCenter
    y: 1
    width: 90
    height: 16
    text: "Round " + (root.game.currentRound ?? "–") + "/" + (root.game.totalRounds ?? "–")
    font.pixelSize: 12
    color: "#e4ffff"
  }
  HudText {
    objectName: "hudCountdown"
    anchors.horizontalCenter: parent.horizontalCenter
    y: 19
    width: 96
    height: 36
    text: root.clockText(root.game.stageCountdownSec)
    color: root.paused ? Theme.amber : root.countdown ? Theme.aqua : "#ecffff"
    font.pixelSize: root.countdown ? 33 : 30
    font.letterSpacing: 0.3
  }
  component Score: HudText {
    y: 25
    width: 31
    height: 30
    font.pixelSize: 23
    font.italic: true
  }
  Score {
    objectName: "hudRedScore"
    x: 49
    text: root.game.redScore ?? "–"
    Accessible.name: "红方比分 " + text
  }
  Score {
    objectName: "hudBlueScore"
    x: root.width - 49 - width
    text: root.game.blueScore ?? "–"
    Accessible.name: "蓝方比分 " + text
  }
  Image {
    id: budget
    anchors.horizontalCenter: parent.horizontalCenter
    y: 63
    width: Math.max(172, root.funds.length * 18 + 54, root.phase.length * 26 + 66)
    height: 62
    source: "../images/budget.png"
    mipmap: true

    HudText {
      objectName: "hudFunds"
      x: 9
      width: parent.width / 2 - 25
      height: parent.height
      text: root.funds
      font.pixelSize: 16
      Accessible.name: "己方当前金币 " + text
    }
    Image {
      anchors.centerIn: parent
      width: 24
      height: 25
      source: "../images/coin.png"
      mipmap: true
    }
    HudText {
      objectName: "hudStage"
      anchors.right: parent.right
      anchors.rightMargin: 9
      width: parent.width / 2 - 25
      height: parent.height
      text: root.phase
      color: root.countdown ? Theme.aqua : Theme.white
      numeric: false
    }
  }
  // 比分不等于本局胜者。只有当前结算报文能占用时钟下方这一行。
  Rectangle {
    id: settlement
    anchors.horizontalCenter: parent.horizontalCenter
    y: 122
    visible: root.game.phase === "settlement"
    width: outcome.implicitWidth + 40
    height: 32
    radius: 2
    color: "#e2141d21"
    border.color: "#9074ccda"
    Row {
      id: outcome
      anchors.centerIn: parent
      spacing: 14
      HudText {
        objectName: "hudResult"
        height: settlement.height
        numeric: false
        text: root.game.resultText ?? "胜者未提供"
        color: root.game.resultText !== undefined ? Theme.aqua : Theme.amber
        font.pixelSize: 18
      }
      Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: 1
        height: 16
        color: "#8bc1e8ee"
      }
      HudText {
        objectName: "hudEndReason"
        height: settlement.height
        numeric: false
        text: root.game.endReasonText ?? "结束原因未提供"
        Accessible.name: "结束原因 " + text
        color: root.game.endReasonText !== undefined ? Theme.white : Theme.amber
        font.pixelSize: 15
      }
    }
  }
  Rectangle {
    anchors.horizontalCenter: parent.horizontalCenter
    y: 59
    width: pauseLabel.implicitWidth + 20
    height: 21
    visible: root.paused
    color: "#ea332510"
    border.color: "#b4ffcf71"
    radius: 2
    HudText {
      id: pauseLabel
      objectName: "hudPaused"
      anchors.centerIn: parent
      text: root.viewModel.infantrySeat ? "比赛暂停" : "比赛暂停 · 恢复后重新核对"
      numeric: false
      color: Theme.amber
    }
  }
}
