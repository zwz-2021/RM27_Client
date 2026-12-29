import QtQuick
import "Theme.js" as Theme

TaskValue {
  required property var reading
  property string unit: ""
  value: reading === undefined ? "未提供" : typeof reading === "boolean" ? (reading ? "是" : "否")
         : String(reading) + unit
  ink: reading === undefined ? Theme.muted : Theme.white
}
