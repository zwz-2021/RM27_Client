import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  objectName: "techCorePanel"
  required property var reading
  horizontalPadding: 16
  verticalPadding: 8

  background: Rectangle {
    color: "#ffffff"
    radius: 8
    border.color: "#dde3ec"
  }

  component ConditionalReading: ColumnLayout {
    id: item
    required property string caption
    required property string key
    required property string value
    required property string rule
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Layout.alignment: Qt.AlignTop
    spacing: 2

    ReadingValue {
      caption: item.caption
      key: item.key
      value: item.value
    }
    Label {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      objectName: item.key + "Rule"
      Accessible.id: objectName
      text: item.rule
      font.pixelSize: 13
      color: "#655543"
      wrapMode: Text.Wrap
    }
  }

  ColumnLayout {
    anchors.fill: parent
    spacing: 5

    RowLayout {
      Layout.fillWidth: true
      Label {
        Layout.fillWidth: true
        text: "科技核心运动状态"
        color: "#17243b"
        font.pixelSize: 17
        font.bold: true
      }
      Label {
        objectName: "techCoreFreshness"
        Accessible.id: objectName
        text: root.reading.freshness ?? ""
        color: root.reading.attention ? "#944400" : "#304d70"
        font.pixelSize: 14
        leftPadding: 10
        rightPadding: 10
        topPadding: 4
        bottomPadding: 4
        background: Rectangle {
          radius: 5
          color: root.reading.attention ? "#ffedd5" : "#ecf3fc"
        }
      }
    }

    GridLayout {
      Layout.fillWidth: true
      columns: root.availableWidth >= 918 ? 5 : root.availableWidth >= 560 ? 3
               : root.availableWidth >= 368 ? 2 : 1
      columnSpacing: 16
      rowSpacing: 7

      ReadingValue {
        Layout.preferredWidth: 1
        caption: "最高可选难度"
        key: "techCoreDifficulty"
        value: root.reading.difficulty ?? ""
      }
      ReadingValue {
        Layout.preferredWidth: 1
        caption: "核心位置"
        key: "techCorePosition"
        value: root.reading.position ?? ""
      }
      ReadingValue {
        Layout.preferredWidth: 1
        caption: "能量单元放入"
        key: "techCorePutin"
        value: root.reading.putin ?? ""
      }
      ReadingValue {
        Layout.preferredWidth: 1
        caption: "能量单元平移"
        key: "techCoreMove"
        value: root.reading.move ?? ""
      }
      ReadingValue {
        Layout.preferredWidth: 1
        caption: "能量单元旋转"
        key: "techCoreRotate"
        value: root.reading.rotate ?? ""
      }
    }

    Frame {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      horizontalPadding: 12
      verticalPadding: 5

      background: Rectangle {
        color: "#edf4fc"
        radius: 6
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
          Label {
            text: "装配难度上限（仅按比赛用时）"
            color: "#304d70"
            font.pixelSize: 14
          }
          Label {
            objectName: "techCoreTimeLimit"
            Accessible.id: objectName
            text: root.reading.timeLimit ?? ""
            font.pixelSize: 17
            font.bold: true
            color: "#153f6b"
          }
          Label {
            leftPadding: 18
            text: "本局四级装配（仅限完成一次）"
            color: "#304d70"
            font.pixelSize: 14
          }
          Label {
            objectName: "techCoreLevelFourCompletion"
            Accessible.id: objectName
            text: root.reading.levelFourCompletion ?? "—"
            font.pixelSize: 17
            font.bold: true
            color: "#153f6b"
          }
        }
        RowLayout {
          Layout.fillWidth: true
          Layout.maximumWidth: 740
          spacing: 12

          Label {
            text: "上一级成功条件"
            color: "#304d70"
            font.pixelSize: 14
          }
          Repeater {
            model: 4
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
          Label {
            text: "时间、前置与限次"
            color: "#304d70"
            font.pixelSize: 14
          }
          GridLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            columns: root.availableWidth >= 1050 ? 4 : 2
            columnSpacing: 12
            rowSpacing: 3
            Repeater {
              model: 4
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

          Label {
            text: "本局最近一次装配结果"
            color: "#304d70"
            font.pixelSize: 14
          }
          Label {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            objectName: "techCoreAssemblyResult"
            Accessible.id: objectName
            text: root.reading.assemblyResult ?? "—"
            textFormat: Text.PlainText
            font.pixelSize: 16
            font.bold: true
            color: "#153f6b"
            wrapMode: Text.Wrap
          }
        }
        RowLayout {
          Layout.fillWidth: true
          spacing: 10

          Label {
            text: "本局进入强制退出缓冲期通知"
            color: "#304d70"
            font.pixelSize: 14
          }
          Label {
            objectName: "techCoreBufferEntry"
            Accessible.id: objectName
            text: root.reading.bufferEntry ?? "—"
            font.pixelSize: 16
            font.bold: true
            color: "#153f6b"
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
      }
    }

    Frame {
      id: conditional
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      horizontalPadding: 12
      verticalPadding: 6

      background: Rectangle {
        radius: 6
        color: "#fff8ee"
      }

      GridLayout {
        id: details
        anchors.fill: parent
        columns: conditional.availableWidth >= 792 ? 3 : conditional.availableWidth >= 448 ? 2 : 1
        columnSpacing: 16
        rowSpacing: 7

        Label {
          Layout.columnSpan: details.columns
          Layout.fillWidth: true
          objectName: "techCoreConditions"
          Accessible.id: objectName
          text: "以下三项的适用性待核实"
          font.pixelSize: 14
          font.bold: true
          color: "#884003"
          wrapMode: Text.Wrap
        }
        ConditionalReading {
          Layout.preferredWidth: 2
          caption: "对方核心状态"
          key: "techCoreEnemy"
          value: root.reading.enemy ?? ""
          rule: "仅己方四级装配可用时有效"
        }
        ConditionalReading {
          Layout.preferredWidth: 2
          caption: "装配总剩余"
          key: "techCoreTotal"
          value: root.reading.total ?? ""
          rule: "仅己方正在四级装配时有效"
        }
        ConditionalReading {
          Layout.columnSpan: details.columns === 2 ? 2 : 1
          Layout.preferredWidth: 3
          caption: "步骤间隔剩余"
          key: "techCoreStep"
          value: root.reading.step ?? ""
          rule: "仅己方正在四级装配或处于战亡临时激活缓冲期时有效"
        }
      }
    }
  }
}
