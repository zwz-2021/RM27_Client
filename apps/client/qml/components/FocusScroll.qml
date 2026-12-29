import QtQuick
import QtQuick.Controls

// 窄窗沿纵向滚动。只响应当前页面内的焦点变化，不抢焦点或改动未提交的表单。
Flickable {
  id: root
  clip: true
  contentWidth: width
  boundsBehavior: Flickable.StopAtBounds
  flickableDirection: Flickable.VerticalFlick
  ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

  function revealFocus() {
    const target = Window.window?.activeFocusItem
    if (!visible || !target || target === root)
      return
    let node = target
    while (node && node !== contentItem)
      node = node.parent
    if (!node)
      return

    const top = target.mapToItem(contentItem, 0, 0).y
    const margin = 16
    const bottom = top + target.height + margin
    if (top - margin < contentY)
      contentY = Math.max(0, top - margin)
    else if (bottom > contentY + height)
      contentY = Math.max(0, Math.min(contentHeight - height, bottom - height))
  }

  Connections {
    target: root.Window.window
    function onActiveFocusItemChanged() { Qt.callLater(root.revealFocus) }
  }
  onHeightChanged: Qt.callLater(revealFocus)
}
