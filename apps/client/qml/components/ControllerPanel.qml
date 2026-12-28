import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
  id: root
  required property QtObject monitor
  required property bool sessionActive
  spacing: 8

  Flow {
    Layout.fillWidth: true
    spacing: 8

    TextField {
      id: portName
      objectName: "controllerPortName"
      Accessible.id: objectName
      Accessible.name: "串口名"
      width: 100
      placeholderText: "COM 号"
      enabled: !root.monitor.busy
    }
    TextField {
      id: baud
      objectName: "controllerBaud"
      Accessible.id: objectName
      Accessible.name: "波特率"
      width: 115
      placeholderText: "波特率"
      enabled: !root.monitor.busy
    }
    ComboBox {
      id: dataBits
      Accessible.name: "数据位"
      width: 100
      model: ["8", "7"]
      displayText: currentText + " 数据位"
      enabled: !root.monitor.busy
    }
    ComboBox {
      id: parity
      Accessible.name: "校验位"
      width: 112
      model: ["N 无校验", "O 奇校验", "E 偶校验"]
      enabled: !root.monitor.busy
    }
    ComboBox {
      id: stopBits
      Accessible.name: "停止位"
      width: 100
      model: ["1", "2"]
      displayText: currentText + " 停止位"
      enabled: !root.monitor.busy
    }
    Button {
      objectName: "controllerPortSwitch"
      Accessible.id: objectName
      text: root.monitor.busy ? "关闭串口" : "只读打开"
      enabled: root.sessionActive || root.monitor.busy
      onClicked: {
        if (root.monitor.busy) {
          root.monitor.close()
          return
        }
        root.monitor.open(portName.text, baud.text, Number(dataBits.currentText),
                          parity.currentText.charAt(0), Number(stopBits.currentText))
      }
    }
  }

  Label {
    objectName: "controllerPortStatus"
    Accessible.id: objectName
    Accessible.name: text
    Layout.fillWidth: true
    text: root.monitor.status + " · 队内帧格式待确认，串口数据不自动转发"
    color: root.monitor.online ? "#29486b" : "#526078"
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
  }
}
