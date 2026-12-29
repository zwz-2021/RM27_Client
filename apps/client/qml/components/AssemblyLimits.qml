import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

GridLayout {
  id: root
  required property var reading
  Layout.fillWidth: true
  columns: width >= 845 ? 2 : 1
  uniformCellWidths: true
  columnSpacing: 14
  rowSpacing: 12

  ReadingGroup {
    heading: "选档条件"
    summary: "时间上限　" + (root.reading.timeLimit ?? "—")
    TaskValue { caption: "本局四级（只限一次）"; value: root.reading.levelFourCompletion ?? "—" }
    TaskValue { caption: "改档限制"; value: root.reading.changeLimits ?? "—" }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
    TaskText {
      text: "上一级成功条件　·　时间、前置与限次"
      color: Theme.muted
      font.pixelSize: 14
    }
    Repeater {
      model: root.reading.prerequisites ?? []
      delegate: TaskValue {
        required property int index
        required property string modelData
        objectName: "techCoreLimits" + (index + 1)
        caption: (index + 1) + " 级　" + modelData
        value: root.reading.limits?.[index] ?? "—"
      }
    }
    TaskText {
      text: "升档先完成上一级。时间上限、成功和限次记录不能代替核心可选难度与本机许可。"
      color: Theme.muted
      font.pixelSize: 14
    }
  }

  ReadingGroup {
    heading: "装配收益"
    summary: "本方新增金币 / 10 秒"
    TaskText {
      objectName: "techCoreUpgrade"
      text: root.reading.upgrade ?? ""
      visible: !!text
      font.bold: true
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
    Repeater {
      model: root.reading.rewards ?? []
      delegate: TaskText {
        required property var modelData
        objectName: "assemblyReward" + modelData.difficulty
        text: modelData.text
      }
    }
    TaskText {
      text: "升级、解锁和防御仅首次完成时获得。地面机器人、前哨站和基地同类防御取最高值。实际收益以实收后勤为准。"
      color: Theme.muted
      font.pixelSize: 14
    }
  }
}
