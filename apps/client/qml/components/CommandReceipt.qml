import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

// 请求号来自本机。传输回执和实收业务状态始终分栏，不能由成功投递推断已经生效。
ColumnLayout {
  id: root
  required property var command
  required property string actionText
  visible: !!command?.requestId
  Layout.fillWidth: true
  spacing: 6

  TaskText {
    text: "本机请求  #" + (root.command?.requestId ?? "—")
    color: Theme.muted
    font.pixelSize: 14
  }
  TaskText {
    text: root.actionText
    font.pixelSize: 18
    font.bold: true
    visible: text.length > 0
  }
  TaskValue {
    caption: "传输"
    value: root.command?.deliveryText ?? ""
    ink: root.command?.delivery === "acknowledged" ? Theme.aqua : Theme.amber
  }
  TaskValue {
    caption: "业务"
    value: root.command?.observationText || "未确认"
    ink: root.command?.observation === "confirmed" ? Theme.aqua : Theme.amber
  }
  TaskText {
    text: root.command?.businessText ?? ""
    visible: !!text && text !== root.command?.observationText
    color: Theme.muted
    font.pixelSize: 14
  }
}
