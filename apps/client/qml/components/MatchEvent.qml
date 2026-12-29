import QtQuick
import RM27.Client 1.0
import "Theme.js" as Theme

// 展示计时只作用于短提示。事件接收顺序和历史由会话维护，不能据此推算图传遮挡。
Rectangle {
  id: root
  required property ClientViewModel viewModel
  required property real hudScale
  required property real maxWidth
  readonly property bool trusted: viewModel.sessionReading.identityReady === true
  property bool singleLine: false
  property int arrivals: 0
  property string description: ""
  property int lastId: -1

  function clear() {
    hold.stop()
    description = ""
    arrivals = 0
    lastId = -1
  }

  function acceptLatest() {
    const items = viewModel.eventReading.history
    if (!enabled || !trusted || !items?.length) {
      clear()
      return
    }
    const item = items[items.length - 1]
    // 只合并屏幕上连续相同的提示，不消掉重复到达的实收记录。
    arrivals = hold.running && item.eventId === lastId && item.text === description ? arrivals + 1 : 1
    lastId = item.eventId
    description = item.text
    hold.restart()
  }

  onEnabledChanged: if (!enabled) clear()
  onTrustedChanged: if (!trusted) clear()
  Connections {
    target: root.viewModel
    function onEventReadingChanged() { root.acceptLatest() }
    function onDraftContextChanged() { root.clear() }
  }
  Timer {
    id: hold
    interval: 3200
  }

  visible: hold.running && description !== ""
  width: Math.min(maxWidth, message.implicitWidth + 26)
  height: message.implicitHeight + 12
  color: "#d00b151a"
  Rectangle {
    width: 3
    height: parent.height
    color: Theme.aqua
  }
  Text {
    id: message
    objectName: "matchEventNotice"
    Accessible.id: objectName
    Accessible.name: text
    x: 14
    y: 6
    width: Math.max(1, root.width - 26)
    text: root.description + (root.arrivals > 1 ? "   ·   实收 " + root.arrivals + " 条" : "")
    textFormat: Text.PlainText
    font.family: Theme.bodyFont
    font.pixelSize: Math.round(15 * root.hudScale)
    font.bold: true
    color: Theme.white
    wrapMode: root.singleLine ? Text.NoWrap : Text.Wrap
    maximumLineCount: root.singleLine ? 1 : 2
    elide: Text.ElideRight
  }
}
