import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property Window targetWindow
  required property QtObject displayMetrics
  readonly property bool fullScreen: targetWindow.visibility === Window.FullScreen
  property bool wasMaximized: false
  readonly property bool choosing: outputs.visible
  readonly property string currentDisplay: displayName(targetWindow.screen)
  Layout.fillWidth: true
  spacing: 8

  onVisibleChanged: {
    if (!visible)
      outputs.close()
  }

  function displayName(output) {
    if (!output)
      return "未识别显示器"
    // 分辨率变化时重新查询。系统读数不可用时只标注 Qt 逻辑尺寸。
    const logical = output.width + "×" + output.height
    const pixels = displayMetrics ? displayMetrics.pixelSize(output.name) : null
    const size = pixels && pixels.width > 0 && pixels.height > 0
      ? pixels.width + "×" + pixels.height : logical + "（逻辑尺寸）"
    return output.name + " · " + size
  }

  function showOn(output) {
    if (!output)
      return
    if (!fullScreen)
      wasMaximized = targetWindow.visibility === Window.Maximized

    // 多个屏幕可共用一个虚拟桌面。只设置 screen 不保证窗口跟过去。
    if (targetWindow.screen !== output) {
      targetWindow.showNormal()
      targetWindow.screen = output
      targetWindow.x = output.virtualX + Math.max(0, Math.floor((output.width - targetWindow.width) / 2))
      targetWindow.y = output.virtualY + Math.max(0, Math.floor((output.height - targetWindow.height) / 2))
    }
    targetWindow.showFullScreen()
  }

  TaskText {
    objectName: "currentDisplay"
    text: "输出屏   " + root.currentDisplay
    font.pixelSize: 14
    color: Theme.muted
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 10
    GlassButton {
      id: choose
      objectName: "chooseDisplay"
      Accessible.name: "选择输出屏 · " + root.currentDisplay
      text: "选屏并全屏  ▾"
      Layout.fillWidth: true
      onClicked: outputs.open()

      Menu {
        id: outputs
        width: Math.max(278, root.width)
        y: choose.height + 3
        margins: 8
        modal: true
        dim: false
        background: Rectangle { color: "#171c20"; border.color: "#657275" }
        Instantiator {
          model: Application.screens
          delegate: MenuItem {
            id: option
            required property var modelData
            required property int index
            objectName: "outputScreen" + index
            Accessible.id: objectName
            height: 42
            text: root.displayName(modelData)
            contentItem: Text {
              text: option.text
              color: option.modelData === root.targetWindow.screen ? Theme.aqua : Theme.white
              font.family: Theme.bodyFont
              font.pixelSize: 15
              verticalAlignment: Text.AlignVCenter
              elide: Text.ElideMiddle
            }
            background: Rectangle { color: option.highlighted ? "#17515b" : "transparent" }
            onTriggered: root.showOn(modelData)
          }
          onObjectAdded: (index, item) => outputs.insertItem(index, item)
          onObjectRemoved: (index, item) => outputs.removeItem(item)
        }
      }
      Connections {
        target: Application
        // 热拔插后必须按新名单选择，不沿用之前的屏幕下标。
        function onScreensChanged() { outputs.close() }
      }
    }

    GlassButton {
      objectName: "toggleFullScreen"
      text: root.fullScreen ? "退出全屏" : "全屏"
      Layout.fillWidth: true
      Layout.minimumWidth: 94
      onClicked: {
        if (!root.fullScreen)
          root.showOn(root.targetWindow.screen)
        else if (root.wasMaximized)
          root.targetWindow.showMaximized()
        else
          root.targetWindow.showNormal()
      }
    }
  }
}
