import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
  id: root
  required property QtObject picker
  readonly property var choice: picker.selection

  title: "RM27 Client · 选机"
  visible: true
  width: 820
  height: 600
  minimumWidth: 570
  minimumHeight: 440
  color: "#f3f5f9"
  palette.windowText: "#17243b"
  palette.highlight: "#2459d0"
  font.pixelSize: 15

  component ChoiceButton: Button {
    id: option
    required property bool selected
    property color accent: "#2459d0"
    Accessible.id: objectName
    Accessible.name: text + (selected ? "（已选）" : "")
    Layout.fillWidth: true
    Layout.preferredWidth: 1
    implicitHeight: 48
    font.bold: selected
    contentItem: Label {
      text: option.text
      font: option.font
      horizontalAlignment: Text.AlignHCenter
      verticalAlignment: Text.AlignVCenter
      color: option.selected ? option.accent : "#334561"
    }
    background: Rectangle {
      radius: 7
      color: option.selected ? Qt.tint("white", Qt.rgba(option.accent.r, option.accent.g, option.accent.b, 0.07))
                             : option.hovered ? "#f6f8fc" : "white"
      border.color: option.selected || option.visualFocus ? option.accent : "#cdd6e3"
      border.width: option.selected || option.visualFocus ? 2 : 1
    }
  }

  ScrollView {
    id: scroll
    visible: !editor.active
    anchors.fill: parent
    contentWidth: availableWidth
    contentHeight: Math.max(availableHeight, panel.height + 36)
    clip: true
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

    Rectangle {
      id: panel
      width: Math.min(704, scroll.availableWidth - 48)
      height: form.implicitHeight + 64
      x: (scroll.availableWidth - width) / 2
      y: Math.max(18, (scroll.availableHeight - height) / 2)
      radius: 14
      color: "white"
      border.color: "#e1e6ef"

      ColumnLayout {
        id: form
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 32
        spacing: 18

        RowLayout {
          Layout.fillWidth: true
          Label {
            text: "RM27  /  选择连接对象"
            font.pixelSize: 24
            font.bold: true
          }
          Item { Layout.fillWidth: true }
          Label {
            objectName: "pickerState"
            Accessible.id: objectName
            text: "未连接"
            color: "#53647e"
          }
        }

        RowLayout {
          spacing: 28
          ColumnLayout {
            spacing: 8
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Label { text: "环境"; font.bold: true }
            RowLayout {
              spacing: 8
              ChoiceButton {
                objectName: "chooseOfficial"
                text: "正式"
                selected: !root.choice.simulation
                onClicked: root.picker.choose(false, root.choice.blue, root.choice.index)
              }
              ChoiceButton {
                objectName: "chooseSimulation"
                text: "模拟"
                selected: root.choice.simulation
                onClicked: root.picker.choose(true, root.choice.blue, root.choice.index)
              }
            }
          }
          ColumnLayout {
            spacing: 8
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Label { text: "阵营"; font.bold: true }
            RowLayout {
              spacing: 8
              ChoiceButton {
                objectName: "chooseRed"
                text: "红方"
                accent: "#bd3545"
                selected: !root.choice.blue
                onClicked: root.picker.choose(root.choice.simulation, false, root.choice.index)
              }
              ChoiceButton {
                objectName: "chooseBlue"
                text: "蓝方"
                selected: root.choice.blue
                onClicked: root.picker.choose(root.choice.simulation, true, root.choice.index)
              }
            }
          }
        }

        ColumnLayout {
          spacing: 8
          Label { text: "连接对象"; font.bold: true }
          RowLayout {
            spacing: 8
            Repeater {
              model: root.picker.targets
              delegate: ChoiceButton {
                required property int index
                required property string modelData
                objectName: "chooseTarget" + index
                text: modelData
                selected: index === root.choice.index
                onClicked: root.picker.choose(root.choice.simulation, root.choice.blue, index)
              }
            }
          }
        }

        Rectangle {
          Layout.fillWidth: true
          implicitHeight: details.implicitHeight + 34
          color: "#f3f6fb"
          radius: 8
          ColumnLayout {
            id: details
            anchors.centerIn: parent
            width: parent.width - 32
            spacing: 8
            Label {
              Layout.fillWidth: true
              objectName: "selectionSummary"
              Accessible.id: objectName
              text: root.choice.summary || "请选择连接对象"
              font.bold: true
              font.pixelSize: 17
              wrapMode: Text.Wrap
            }
            Label {
              Layout.fillWidth: true
              objectName: "selectionEndpoints"
              Accessible.id: objectName
              text: root.choice.error || root.choice.endpoints || "选择后显示席位、接入编号和网络地址。"
              color: root.choice.error ? "#b42318" : "#53647e"
              wrapMode: Text.WrapAnywhere
              textFormat: Text.PlainText
            }
            Label {
              Layout.fillWidth: true
              objectName: "selectionPermissions"
              Accessible.id: objectName
              readonly property var entries: root.choice.permissions || []
              readonly property string registered: entries.filter(row => row.configured).map(row => row.title).join("、")
              visible: entries.length > 0
              text: registered ? "本机已登记  ·  " + registered : "未登记操作许可，仅接收数据"
              color: registered ? "#8b4b15" : "#53647e"
              wrapMode: Text.Wrap
            }
          }
        }
        RowLayout {
          spacing: 16
          Label {
            Layout.fillWidth: true
            text: "确认连接后才启动接收。两台步兵全程只读。"
            color: "#53647e"
            font.pixelSize: 14
            wrapMode: Text.Wrap
          }
          Button {
            objectName: "openConnectionSettings"
            Accessible.id: objectName
            text: "高级设置"
            enabled: root.choice.canEdit
            implicitHeight: 44
            onClicked: {
              // 其他窗口可能已保存新副本。重开表单时重新读取所选身份。
              root.picker.choose(root.choice.simulation, root.choice.blue, root.choice.index)
              editor.active = root.choice.canEdit
            }
          }
          Button {
            objectName: "connectSelection"
            Accessible.id: objectName
            text: "连接"
            highlighted: true
            enabled: root.choice.ready
            implicitWidth: 128
            implicitHeight: 44
            font.bold: true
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
    sourceComponent: ConnectionSettings {
      picker: root.picker
      onFinished: editor.active = false
    }
  }
}
