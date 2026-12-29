import QtQuick
import QtQuick.Controls
import RM27.Client 1.0
import "Theme.js" as Theme

Item {
  id: root
  required property ClientViewModel viewModel
  required property string linkText
  required property string identityText
  required property string videoText
  required property real hudScale
  readonly property bool ready: viewModel.sessionReading.identityReady === true
  readonly property bool opened: section !== ""
  readonly property real panelRight: opened ? x + panel.x + panel.width : 0
  property string section: ""
  width: Math.round(24 * hudScale)
  height: Math.round(131 * hudScale)

  function close() {
    section = ""
  }

  function systemLines() {
    const lines = [linkText, identityText, videoText]
    if (ready && viewModel.penaltyReading.received)
      lines.push("最近判罚 · " + viewModel.penaltyStatusText + " · 对象未知\n" + viewModel.penaltySummary)
    const history = viewModel.eventReading.history
    if (ready && history?.length) {
      for (let i = history.length - 1; i >= 0; --i)
        lines.push("· " + history[i].text)
    }
    return lines
  }

  function robotLines() {
    if (!ready)
      return [identityText, "等待本机有效数据"]
    if (viewModel.infantrySeat) {
      // 性能同步与静态上限分别上报，不能从上限或席位反推默认选项。
      const reading = viewModel.performanceReading
      return ["性能同步 · 只读 · " + (reading.freshness ?? "等待同步"),
              "底盘　" + (reading.chassis ?? "—"),
              "发射机构　" + (reading.shooter ?? "—")]
    }
    const permission = viewModel.moduleRows.find(row => row.field === "modular_42mm")
    const lines = ["重装 · 等级 " + (viewModel.staticReading.level ?? "未提供"),
                   "42 mm 安装权限 · " + (permission?.text ?? "等待同步")]
    if (viewModel.staticReading.reportsAlive === true)
      lines.push("G  核对装配    ·    B  资源补给")
    const respawn = viewModel.sessionNotices.find(row => row.key === "respawn")
    if (respawn)
      lines.push(respawn.text)
    for (const key of ["confirmRespawn", "immediateRespawn"]) {
      const command = viewModel.commandStates[key]
      const action = key === "confirmRespawn" ? "免费复活" : "立即复活"
      if (command?.requestId)
        lines.push(action + " #" + command.requestId + " · " + command.deliveryText + " · " + command.observationText)
    }
    return lines
  }

  onEnabledChanged: if (!enabled) close()
  onReadyChanged: close()
  onVisibleChanged: if (!visible) close()
  Connections {
    target: root.viewModel
    function onDraftContextChanged() { root.close() }
  }
  Shortcut {
    sequence: "Esc"
    enabled: root.visible && root.enabled && root.opened
    autoRepeat: false
    onActivated: root.close()
  }

  component EdgeTab: Button {
    id: tab
    required property string sectionId
    readonly property bool selected: root.section === sectionId
    Accessible.id: objectName
    Accessible.name: text + "消息"
    Accessible.description: selected ? "点击或按 Esc 收起" : "点击展开"
    width: root.width
    height: Math.round(56 * root.hudScale)
    padding: 0
    hoverEnabled: true
    onClicked: root.section = selected ? "" : sectionId
    contentItem: HudText {
      text: tab.text.split("").join("\n")
      numeric: false
      font.pixelSize: Math.round(14 * root.hudScale)
      color: tab.selected ? Theme.aqua : "#e3ffff"
    }
    background: Rectangle {
      topLeftRadius: 5
      bottomLeftRadius: 5
      color: tab.selected ? "#d816444e" : tab.hovered ? "#c5165563" : "#9413353c"
      border.width: tab.visualFocus ? 2 : 1
      border.color: tab.visualFocus || tab.selected ? Theme.aqua : "#a8bbf3f7"
    }
  }
  EdgeTab {
    objectName: "systemMessages"
    sectionId: "system"
    text: "系统"
  }
  EdgeTab {
    objectName: "robotMessages"
    sectionId: "robot"
    anchors.bottom: parent.bottom
    text: "机器人"
  }
  Rectangle {
    id: panel
    visible: root.opened
    x: root.width - 1
    width: Math.min(root.parent.width / 2 - x - 18, Math.round(285 * root.hudScale))
    readonly property int margin: Math.round(12 * root.hudScale)
    readonly property real maxExtra: Math.max(0, root.y - 132 * root.hudScale)
    height: Math.max(root.height, Math.min(history.implicitHeight + 18, root.height + maxExtra))
    y: root.height - height
    color: "#dc0c1014"
    border.color: "#accae1e4"

    FocusScroll {
      x: panel.margin
      y: 9
      width: panel.width - x * 2
      height: parent.height - 2 * y
      contentHeight: history.implicitHeight
      onVisibleChanged: if (visible) contentY = 0
      Column {
        id: history
        width: parent.width - 4
        y: Math.max(0, (panel.height - height) / 2 - 9)
        spacing: Math.round(5 * root.hudScale)
        Repeater {
          model: !root.opened ? [] : root.section === "system" ? root.systemLines() : root.robotLines()
          delegate: Text {
            required property int index
            required property string modelData
            objectName: "sideMessage" + index
            Accessible.id: objectName
            Accessible.name: modelData
            width: parent.width
            font.family: Theme.bodyFont
            font.pixelSize: Math.round(14 * root.hudScale)
            font.bold: index === 0
            text: modelData
            textFormat: Text.PlainText
            color: index === 0 ? Theme.aqua : index > 3 ? Theme.muted : Theme.white
            elide: Text.ElideRight
            maximumLineCount: index >= 3 ? 3 : 1
            wrapMode: Text.Wrap
          }
        }
      }
    }
  }
}
