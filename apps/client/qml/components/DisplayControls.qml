import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
  id: root
  required property Window targetWindow
  required property QtObject displayMetrics
  readonly property bool fullScreen: targetWindow.visibility === Window.FullScreen
  property bool wasMaximized: false
  spacing: 6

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

  Button {
    id: choose
    objectName: "chooseDisplay"
    Accessible.id: objectName
    Accessible.name: "输出屏 · " + root.displayName(root.targetWindow.screen)
    text: root.targetWindow.width >= 1050 ? Accessible.name : "选屏"
    focusPolicy: Qt.NoFocus
    onClicked: outputs.open()
    ToolTip.visible: hovered
    ToolTip.text: "选择显示器并全屏显示当前工作台"

    Menu {
      id: outputs
      y: choose.height
      Instantiator {
        model: Application.screens
        delegate: MenuItem {
          required property var modelData
          text: root.displayName(modelData)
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

  Button {
    objectName: "toggleFullScreen"
    Accessible.id: objectName
    text: root.fullScreen ? "退出全屏" : "全屏"
    focusPolicy: Qt.NoFocus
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
