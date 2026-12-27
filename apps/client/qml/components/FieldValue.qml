import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Label {
  required property string caption
  required property string reading
  property string unit: " 米"
  Accessible.id: objectName
  Layout.fillWidth: true
  font.pixelSize: 14
  color: reading === "—" ? "#64748b" : "#17243b"
  text: reading ? caption + " " + reading + (reading === "—" ? "" : unit) : ""
}
