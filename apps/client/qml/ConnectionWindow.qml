import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "components/Theme.js" as Theme

ApplicationWindow {
  id: root
  required property QtObject picker
  readonly property var choice: picker.selection
  readonly property bool compact: width < 1010

  title: "RM27 Client · 选机"
  visible: true
  width: Math.min(1280, Screen.desktopAvailableWidth - 24)
  height: Math.min(720, Screen.desktopAvailableHeight - 50)
  minimumWidth: 570
  minimumHeight: 440
  color: "#0a1118"
  font.family: Theme.bodyFont
  font.pixelSize: 16

  background: Image {
    source: "images/lobby.png"
    fillMode: Image.PreserveAspectCrop
    Rectangle {
      anchors.fill: parent
      gradient: Gradient {
        GradientStop { position: 0; color: "#1a020912" }
        GradientStop { position: 1; color: "#30040a13" }
      }
    }
    Column {
      visible: !editor.active && panel.y > 100
      x: 35
      y: 26
      Text {
        text: "RM27"
        color: "white"
        font.family: "Arial Black"
        font.italic: true
        font.pixelSize: 36
        font.letterSpacing: -1
        style: Text.Raised
        styleColor: "#ba000000"
      }
      Text {
        x: 4
        text: "自定义终端"
        color: "white"
        font.pixelSize: 12
        font.letterSpacing: 7
        font.bold: true
      }
    }
  }

  component Heading: Label {
    font.bold: true
    font.pixelSize: 17
    color: "white"
  }

  component Group: Pane {
    padding: 16
    Layout.fillHeight: true
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    background: Rectangle {
      radius: 2
      color: "#17050809"
      border.color: "#41a9b0b1"
    }
  }

  component Option: GlassButton {
    Layout.fillWidth: true
    Layout.preferredWidth: 1
    Layout.minimumWidth: 65
  }

  ScrollView {
    id: scroll
    visible: !editor.active
    anchors.fill: parent
    contentWidth: availableWidth
    contentHeight: Math.max(availableHeight, panel.height + 32)
    clip: true
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

    GlassPanel {
      id: panel
      width: Math.min(root.compact ? 700 : 1068, scroll.availableWidth - 36)
      height: form.implicitHeight + 42
      x: Math.round((scroll.availableWidth - width) / 2)
      y: Math.max(16, Math.round((scroll.availableHeight - height) / 2))

      ColumnLayout {
        id: form
        width: parent.width - 48
        x: 24
        y: 21
        spacing: 18
        RowLayout {
          Layout.leftMargin: 4
          Layout.rightMargin: 4
          Layout.minimumHeight: 36
          spacing: 8
          Heading {
            text: "连接设置"
            font.pixelSize: 23
            font.letterSpacing: 1
          }
          Item { Layout.fillWidth: true }
          Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: "#a8aeb0" }
          Label {
            objectName: "pickerState"
            Accessible.id: objectName
            text: "未连接"
            color: "#a8aeb0"
            font.pixelSize: 15
          }
        }

        GridLayout {
          columns: root.compact ? 1 : 3
          rowSpacing: 12
          columnSpacing: 18
          Layout.fillWidth: true

          Group {
            Layout.preferredWidth: 205
            contentItem: GridLayout {
              columns: root.compact ? 2 : 1
              columnSpacing: 24
              rowSpacing: 18
              ColumnLayout {
                spacing: 12
                Heading { text: "环境" }
                RowLayout {
                  spacing: 8
                  Option {
                    objectName: "chooseOfficial"
                    text: "正式"
                    selected: !root.choice.simulation
                    onClicked: root.picker.choose(false, root.choice.blue, root.choice.index)
                  }
                  Option {
                    objectName: "chooseSimulation"
                    text: "模拟"
                    selected: root.choice.simulation
                    onClicked: root.picker.choose(true, root.choice.blue, root.choice.index)
                  }
                }
              }
              ColumnLayout {
                spacing: 12
                Heading { text: "阵营" }
                RowLayout {
                  spacing: 8
                  Option {
                    objectName: "chooseRed"
                    text: "红方"
                    accent: "#ff827d"
                    teamOption: true
                    selected: !root.choice.blue
                    onClicked: root.picker.choose(root.choice.simulation, false, root.choice.index)
                  }
                  Option {
                    objectName: "chooseBlue"
                    text: "蓝方"
                    accent: "#70cbff"
                    teamOption: true
                    selected: root.choice.blue
                    onClicked: root.picker.choose(root.choice.simulation, true, root.choice.index)
                  }
                }
              }
              Item { visible: !root.compact; Layout.fillHeight: true }
            }
          }

          Group {
            Layout.preferredWidth: 460
            contentItem: ColumnLayout {
              spacing: 12
              Heading { text: "选择连接对象" }
              GridLayout {
                columns: 2
                rowSpacing: 10
                columnSpacing: 10
                Layout.fillWidth: true
                Repeater {
                  model: root.picker.targets
                  delegate: TargetButton {
                    required property int index
                    required property string modelData
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    objectName: "chooseTarget" + index
                    text: modelData
                    blue: root.choice.blue
                    seat: root.picker.targetSeats[index]
                    selected: index === root.choice.index
                    onClicked: root.picker.choose(root.choice.simulation, root.choice.blue, index)
                  }
                }
              }
              Item { Layout.fillHeight: true; visible: parent.height > 215 }
            }
          }

          Group {
            Layout.preferredWidth: 319
            contentItem: ColumnLayout {
              spacing: 6
              Heading { text: "连接信息" }
              ConnectionSummary {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                choice: root.choice
              }
              Item { Layout.fillHeight: true }
            }
          }
        }

        RowLayout {
          spacing: 12
          Layout.alignment: Qt.AlignRight
          GlassButton {
            id: advanced
            objectName: "openConnectionSettings"
            text: "高级设置"
            enabled: root.choice.canEdit
            implicitWidth: 135
            implicitHeight: 43
            font.pixelSize: 16
            onClicked: {
              // 重读本次选择，其他窗口可能已经更新过设置。
              root.picker.choose(root.choice.simulation, root.choice.blue, root.choice.index)
              editor.active = root.choice.canEdit
            }
          }
          GlassButton {
            objectName: "connectSelection"
            text: "连接"
            highlighted: true
            enabled: root.choice.ready
            implicitWidth: 195
            implicitHeight: 43
            font.pixelSize: 16
            onClicked: root.picker.confirm()
          }
        }
      }
    }
  }

  Loader {
    id: editor
    anchors.fill: parent
    active: false
    focus: active
    sourceComponent: ConnectionSettings {
      picker: root.picker
      onFinished: {
        editor.active = false
        advanced.forceActiveFocus(Qt.TabFocusReason)
      }
    }
  }
}
