import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ReadingGroup {
  id: root
  required property ClientViewModel viewModel
  readonly property bool ready: viewModel.sessionReading.identityReady === true
  readonly property var rows: ready ? viewModel.buffRows : []
  heading: "本机增益"
  summaryId: "buffHint"
  summary: !ready ? "等待本机身份" : rows.length ? rows.length + " 项记录" : "未收到本机增益"
  summaryColor: rows.length ? Theme.aqua : Theme.muted

  TaskText {
    text: "每类保留最后一次上报。估算时间仅供参考，同步超时后只显示历史值。"
    color: Theme.muted
    font.pixelSize: 14
  }
  Repeater {
    model: root.rows
    delegate: BuffRow { compact: root.availableWidth < 810 }
  }
}
