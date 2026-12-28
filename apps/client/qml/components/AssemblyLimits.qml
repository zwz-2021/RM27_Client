import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  required property var reading
  required property bool wide
  // 两组都按目标难度排列，即使缺少本局记录也要保留四级占位。
  readonly property int levelCount: 4

  Layout.fillWidth: true
  Layout.minimumWidth: 0
  horizontalPadding: 12
  verticalPadding: 5

  background: Rectangle {
    color: "#edf4fc"
    radius: 6
  }

  component Caption: Label {
    color: "#304d70"
    font.pixelSize: 14
  }

  component ResultValue: Label {
    Accessible.id: objectName
    font.pixelSize: 16
    font.bold: true
    color: "#153f6b"
  }

  ColumnLayout {
    anchors.fill: parent
    spacing: 3

    Label {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      objectName: "techCoreUpgrade"
      Accessible.id: objectName
      Accessible.name: text
      text: root.reading.upgrade ?? ""
      visible: text.length > 0
      color: "#304d70"
      font.pixelSize: 14
      wrapMode: Text.Wrap
    }
    Label {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      objectName: "techCoreChangeLimits"
      Accessible.id: objectName
      text: "改档限制 · " + (root.reading.changeLimits ?? "—")
      color: "#153f6b"
      font.pixelSize: 14
      font.bold: true
      wrapMode: Text.Wrap
    }
    RowLayout {
      spacing: 10
      Caption {
        text: "装配难度上限（仅按比赛用时）"
      }
      ResultValue {
        objectName: "techCoreTimeLimit"
        text: root.reading.timeLimit ?? ""
        font.pixelSize: 17
      }
      Caption {
        leftPadding: 18
        text: "本局四级装配（仅限完成一次）"
      }
      ResultValue {
        objectName: "techCoreLevelFourCompletion"
        text: root.reading.levelFourCompletion ?? "—"
        font.pixelSize: 17
      }
    }
    RowLayout {
      Layout.fillWidth: true
      Layout.maximumWidth: 740
      spacing: 12

      Caption {
        text: "上一级成功条件"
      }
      Repeater {
        model: root.levelCount
        Label {
          required property int index
          Layout.fillWidth: true
          Layout.preferredWidth: 1
          horizontalAlignment: Text.AlignHCenter
          objectName: "techCorePrerequisite" + (index + 1)
          Accessible.id: objectName
          text: (index + 1) + " 级 · " + (root.reading.prerequisites?.[index] ?? "—")
          font.pixelSize: 14
          font.bold: true
          color: "#153f6b"
        }
      }
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: 12
      Caption {
        text: "时间、前置与限次"
      }
      GridLayout {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        columns: root.wide ? 4 : 2
        columnSpacing: 12
        rowSpacing: 3
        Repeater {
          model: root.levelCount
          Label {
            required property int index
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredWidth: 1
            objectName: "techCoreLimits" + (index + 1)
            Accessible.id: objectName
            text: (index + 1) + " 级 · " + (root.reading.limits?.[index] ?? "—")
            color: "#153f6b"
            font.pixelSize: 14
            wrapMode: Text.Wrap
          }
        }
      }
    }
    Label {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      objectName: "techCoreTimeRule"
      Accessible.id: objectName
      text: "升到下一级须先完成上一级。时间上限和完成记录不代表可选难度或操作许可。"
      color: "#304d70"
      font.pixelSize: 13
      wrapMode: Text.Wrap
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: 10

      Caption {
        text: "本局最近一次装配结果（无请求编号）"
      }
      ResultValue {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        objectName: "techCoreAssemblyResult"
        text: root.reading.assemblyResult ?? "—"
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
      }
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: 10

      Caption {
        text: "本局进入强制退出缓冲期通知"
      }
      ResultValue {
        objectName: "techCoreBufferEntry"
        text: root.reading.bufferEntry ?? "—"
      }
      Label {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        objectName: "techCoreBufferRule"
        Accessible.id: objectName
        text: "已收到不代表仍在缓冲期。"
        color: "#304d70"
        font.pixelSize: 13
        wrapMode: Text.Wrap
      }
    }
    Caption {
      text: "装配收益 · 本方每 10 秒新增金币"
      font.bold: true
    }
    Repeater {
      model: root.reading.rewards ?? []
      Label {
        required property var modelData
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        objectName: "assemblyReward" + modelData.difficulty
        Accessible.id: objectName
        Accessible.name: text
        text: modelData.text
        color: "#153f6b"
        font.pixelSize: 14
        wrapMode: Text.Wrap
      }
    }
    Caption {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      wrapMode: Text.Wrap
      text: "升级、解锁和防御只在首次完成时获得。地面机器人、前哨站和基地的同类防御取最高值。实际收益须核对后勤记录。"
    }
  }
}
