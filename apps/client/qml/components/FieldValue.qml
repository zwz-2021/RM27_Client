import QtQuick
import "Theme.js" as Theme

TaskText {
  required property string caption
  required property string reading
  property string unit: " m"
  visible: reading.length > 0
  font.pixelSize: 14
  color: reading === "—" ? Theme.muted : Theme.white
  text: caption + "  " + reading + (reading === "—" ? "" : unit)
}
