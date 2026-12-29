import QtQuick
import "Theme.js" as Theme

Rectangle {
  radius: 5
  border.color: "#464848"
  gradient: Gradient {
    GradientStop { position: 0; color: Theme.glassTop }
    GradientStop { position: 1; color: Theme.glassBottom }
  }

  // 边缘收暗，避免为静态面板引入额外的离屏纹理。
  Repeater {
    model: 4
    Rectangle {
      required property int index
      z: -1
      x: -(index + 1) * 2
      y: x + 4
      width: parent.width - 2 * x
      height: parent.height - 2 * x
      radius: 6 + index * 2
      color: "#21000000"
    }
  }
}
