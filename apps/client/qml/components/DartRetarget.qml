import QtQuick
import QtQuick.Layouts
import "Theme.js" as Theme

// 事件 9 缺少开闸编号。人工核实的命中和余次只在这张表单中保留。
ColumnLayout {
  id: root
  required property string targetName
  signal confirmed(string seconds, bool hit, bool unused)
  spacing: 8

  TaskText {
    text: "完全开闸时  ·  比赛已过秒数"
    font.pixelSize: 14
    color: Theme.muted
  }
  GlassField {
    id: opened
    objectName: "retargetOpenedSeconds"
    Accessible.name: "本次完全开启时比赛已过秒数"
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    placeholderText: "填官方记录，勿填倒计时"
    validator: RegularExpressionValidator { regularExpression: /[0-9]+/ }
    inputMethodHints: Qt.ImhDigitsOnly
    onTextChanged: {
      hit.checked = false
      unused.checked = false
    }
  }
  GlassCheck {
    id: hit
    objectName: "verifyDartHit"
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    enabled: opened.acceptableInput
    text: "本次开闸己方已命中前哨站"
  }
  GlassCheck {
    id: unused
    objectName: "verifyRetargetUnused"
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    enabled: opened.acceptableInput
    text: "本次开闸尚未改选"
  }
  GlassButton {
    objectName: "confirmDartRetarget"
    Layout.fillWidth: true
    enabled: opened.acceptableInput && hit.checked && unused.checked
    text: (root.width < 215 ? "改选 · " : "确认改选 · ") + root.targetName
    highlighted: true
    onClicked: root.confirmed(opened.text, hit.checked, unused.checked)
  }
}
