import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
  readonly property real progressRatio: viewModel.respawnProgressRatio

  objectName: "respawnPanel"
  padding: 20

  ColumnLayout {
    anchors.fill: parent
    spacing: 10

    StatusSummary {
      key: "respawn"
      heading: "复活状态"
      status: root.viewModel.respawnStatusText
      summary: root.viewModel.respawnSummary
    }
    // 负值表示缺少进度依据。仅限制读条长度，文字保留实收的分子和分母。
    ProgressBar {
      Layout.fillWidth: true
      Accessible.name: "复活读条"
      visible: root.progressRatio >= 0
      value: Math.min(1, Math.max(0, root.progressRatio))
    }
    Label {
      Layout.fillWidth: true
      objectName: "respawnLife"
      Accessible.id: objectName
      text: root.viewModel.respawnLife
      wrapMode: Text.Wrap
    }
  }
}
