import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "Theme.js" as Theme

// 只收拢需要常显的提示，不抢焦点。暂停、比赛时钟和最近判罚保留在各自的位置。
Label {
  id: root
  required property ClientViewModel viewModel
  required property QtObject indicators
  required property bool respawnVisible
  required property bool inHeader
  readonly property var session: viewModel.sessionReading
  readonly property var issues: orderedWarnings()
  readonly property string details: issues.map(item => item.full).join("\n")

  function orderedWarnings() {
    const warnings = []
    function add(full, shortText) {
      warnings.push({ full: full, shortText: shortText })
    }
    if (viewModel.startupError)
      add("启动异常 · 按 P 查看原因", "启动异常")
    if (indicators.stopped)
      add("数据源已停止 · 按 P 重新启动", "已停止")

    const notices = viewModel.sessionNotices
    for (const row of notices) {
      if (row.key === "connection" && !indicators.stopped)
        add(session.connection === "retry_waiting" ? "连接中断 · 等待重连" : row.text, row.text)
      if (row.key === "identity" || row.key === "type")
        add(row.text, "身份待核")
    }

    const video = indicators.video
    if (indicators.online && video && !indicators.videoLive) {
      if (!session.identityReady)
        add("身份待核 · 图传未显示", "图传已隐藏")
      else
        add(video.warning, video.expired ? "图传过期" : "等待新画面")
    }

    const subscriptions = indicators.subscriptionOrder
    for (let index = 0; index < subscriptions.failures; ++index) {
      const topic = subscriptions.rows[index]
      const subject = topic.label || topic.topic
      add(subject + topic.subscriptionText, subject + (topic.subscription === "denied" ? "拒订" : "订阅失败"))
    }
    for (const row of notices) {
      if (row.warning && (row.key === "stage" || (row.key === "respawn" && !respawnVisible)))
        add(row.text, row.text)
    }
    if (viewModel.logWriteError)
      add("日志已停写 · 按 P 查看原因", "日志停写")
    return warnings
  }

  function summary() {
    if (!issues.length)
      return ""
    const first = issues[0].full
    const second = issues.length > 1 ? "　·　" + issues[1].shortText : ""
    return first + second + (issues.length > 2 ? "　另有 " + (issues.length - 2) + " 项" : "")
  }

  objectName: "sessionNotices"
  Accessible.id: objectName
  Accessible.description: details
  visible: text.length > 0
  text: summary()
  textFormat: Text.PlainText
  padding: inHeader ? 4 : 8
  leftPadding: inHeader ? 7 : 15
  rightPadding: leftPadding
  color: Theme.amber
  font.pixelSize: inHeader ? 14 : 16
  font.family: Theme.bodyFont
  font.bold: true
  horizontalAlignment: Text.AlignHCenter
  wrapMode: inHeader ? Text.NoWrap : Text.Wrap
  maximumLineCount: inHeader ? 1 : 2
  elide: Text.ElideRight
  background: Rectangle { color: "#eb282319"; border.color: "#d8b165"; radius: 3 }
  HoverHandler { id: hover }
  ToolTip.visible: visible && hover.hovered && (truncated || issues.length > 1)
  ToolTip.text: details
}
