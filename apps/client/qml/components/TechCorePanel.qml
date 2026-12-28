import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
  id: root
  objectName: "techCorePanel"
  required property var reading
  property var command: ({})
  horizontalPadding: 16
  verticalPadding: 8

  // 只维护固定的显示顺序。刷新时读取本次报文，避免因状态文字变化而重建所有格子。
  readonly property var motionFields: [
    { caption: "最高可选难度", key: "techCoreDifficulty", field: "difficulty" },
    { caption: "核心位置", key: "techCorePosition", field: "position" },
    { caption: "能量单元放入", key: "techCorePutin", field: "putin" },
    { caption: "能量单元平移", key: "techCoreMove", field: "move" },
    { caption: "能量单元旋转", key: "techCoreRotate", field: "rotate" }
  ]

  function motionColumns()
  {
    if (availableWidth >= 918) {
      return motionFields.length
    }
    if (availableWidth >= 560) {
      return 3
    }
    return availableWidth >= 368 ? 2 : 1
  }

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

    Label {
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      objectName: "assemblyRequestStatus"
      Accessible.id: objectName
      Accessible.name: text
      visible: !!root.command.requestId
      text: visible ? "本机请求 #" + root.command.requestId + " · " + root.command.operationText
                      + " · " + root.command.difficulty + " 级 · " + root.command.text : ""
      wrapMode: Text.Wrap
      color: "#153f6b"
      font.bold: true
    }

    GridLayout {
      Layout.fillWidth: true
      columns: root.motionColumns()
      columnSpacing: 16
      rowSpacing: 7

      Repeater {
        model: root.motionFields
        ReadingValue {
          required property var modelData
          Layout.preferredWidth: 1
          caption: modelData.caption
          key: modelData.key
          value: root.reading[modelData.field] ?? ""
        }
      }
    }

    Label {
      Layout.fillWidth: true
      text: "按目标难度核对动作 · 各档均需选档和确认。三级、四级请分别核对 P、Q 轴旋转，确认后不得再干预单元。"
      wrapMode: Text.Wrap
      font.bold: true
      color: "#304d70"
    }
    Repeater {
      model: root.reading.steps ?? []
      Label {
        required property var modelData
        Layout.fillWidth: true
        objectName: "assemblySteps" + modelData.difficulty
        Accessible.id: objectName
        Accessible.name: text
        text: modelData.text
        wrapMode: Text.Wrap
        color: "#304d70"
      }
    }

    AssemblyLimits {
      reading: root.reading
      wide: root.availableWidth >= 1050
    }

    // 下列条件无法单凭实收秒数确认，始终与值一起呈现。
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
          rule: root.reading.opponentRule ?? ""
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
