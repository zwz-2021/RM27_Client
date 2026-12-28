import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

Frame {
  id: root
  required property ClientViewModel viewModel
  readonly property var field: viewModel.draftField
  readonly property bool useMap: target.currentIndex === 0
  readonly property bool picking: useMap && field.blue !== undefined

  readonly property var markState: viewModel.commandStates.mapClick
  readonly property string accessError: viewModel.operationAccessError("mapClick")
  property string refusal: ""
  property bool submitted: false

  function edited()
  {
    refusal = ""
    submitted = false
  }

  function sendMark()
  {
    refusal = viewModel.sendMapClick(viewModel.draftContext, scope.currentIndex, recipients.text,
                                     style.currentIndex + 1, iconCode.text, target.currentIndex + 1,
                                     xInput.text, yInput.text, opponent.text)
    submitted = refusal.length === 0
  }

  // 接收范围从 0 开始，标记类型和目标从 1 开始。字段适用范围和编号校验统一交给视图接口。
  function checkDraft()
  {
    const styleCode = style.currentIndex + 1
    const targetCode = target.currentIndex + 1
    return viewModel.checkMapDraft(viewModel.draftContext, scope.currentIndex, recipients.text,
                                   styleCode, iconCode.text, targetCode, xInput.text, yInput.text, opponent.text)
  }

  component DraftInput: TextField {
    onTextChanged: root.edited()
    Layout.fillWidth: true
    Layout.minimumWidth: 0
  }

  padding: 16
  background: Rectangle { color: "#ffffff"; border.color: "#dde3ec"; radius: 8 }

  ColumnLayout {
    anchors.fill: parent
    spacing: 8
    Label {
      text: "指挥标记 · 核对接收范围和目标"
      font.bold: true
      font.pixelSize: 16
      color: "#153f6b"
    }
    GridLayout {
      Layout.fillWidth: true
      columns: root.availableWidth >= 740 ? 4 : 2
      columnSpacing: 10
      rowSpacing: 6
      Label { text: "接收范围" }
      ComboBox {
        onCurrentIndexChanged: root.edited()
        id: scope
        Accessible.name: "接收范围"
        Layout.fillWidth: true
        model: ["指定编号", "广播（不含哨兵）", "广播（含哨兵）"]
      }
      Label { text: "己方编号" }
      DraftInput {
        id: recipients
        objectName: "markRecipients"
        Accessible.id: objectName
        Accessible.name: "己方接收编号"
        enabled: scope.currentIndex === 0
        placeholderText: enabled ? (root.field.blue ? "例如 101,107" : "例如 1,7") : "广播无需指定"
      }
      Label { text: "标记类型" }
      ComboBox {
        onCurrentIndexChanged: root.edited()
        id: style
        Accessible.name: "标记类型"
        Layout.fillWidth: true
        model: ["攻击", "防御", "警戒", "自定义"]
      }
      Label { text: "自定义图标" }
      DraftInput {
        id: iconCode
        Accessible.name: "自定义图标"
        enabled: style.currentIndex === 3
        placeholderText: enabled ? "C–L、N、O、Q–Z" : ""
      }
      Label { text: "目标" }
      ComboBox {
        onCurrentIndexChanged: root.edited()
        id: target
        Accessible.name: "标记目标"
        Layout.fillWidth: true
        model: ["地图坐标", "对方机器人"]
      }
      Label { text: root.useMap ? "场地坐标（米）" : "对方编号" }
      RowLayout {
        Layout.fillWidth: true
        DraftInput {
          id: xInput
          objectName: "markX"
          Accessible.id: objectName
          Accessible.name: "场地 X 米"
          visible: root.useMap
          placeholderText: "X  0–" + root.field.width
        }
        DraftInput {
          id: yInput
          objectName: "markY"
          Accessible.id: objectName
          Accessible.name: "场地 Y 米"
          visible: root.useMap
          placeholderText: "Y  0–" + root.field.height
        }
        DraftInput {
          id: opponent
          Accessible.name: "对方编号"
          visible: target.currentIndex === 1
          placeholderText: "对方机器人 ID"
        }
      }
    }
    Label {
      objectName: "markDraftResult"
      Accessible.id: objectName
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      textFormat: Text.PlainText
      text: root.submitted ? "本次标记已提交。修改草稿后可重新核对。" : root.checkDraft()
      font.bold: true
      color: "#153f6b"
      wrapMode: Text.Wrap
    }
    RowLayout {
      Layout.fillWidth: true
      Button {
        objectName: "sendMapClick"
        Accessible.id: objectName
        text: "确认发送标记"
        enabled: !root.submitted && !root.accessError
        onClicked: root.sendMark()
      }
      Label {
        objectName: "mapClickRefusal"
        Accessible.id: objectName
        Layout.fillWidth: true
        text: root.refusal || root.accessError
        textFormat: Text.PlainText
        color: "#8B3B0F"
        wrapMode: Text.Wrap
      }
    }
    Label {
      objectName: "mapClickTransmission"
      Accessible.id: objectName
      Accessible.name: text
      Layout.fillWidth: true
      text: root.markState ? "最近提交 · " + root.markState.text : "尚未提交标记"
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }
    Label {
      visible: root.picking
      text: draftField.loadFailed ? "地图无法加载，请手填坐标。"
            : (root.field.blue ? "蓝方视角 · 原点在右上" : "红方视角 · 原点在左下")
              + " · 点选地图填写坐标。7 为己方哨兵，黄点为本地目标。"
      Layout.fillWidth: true
      color: "#304d70"
      wrapMode: Text.Wrap
    }
    MapDraftField {
      id: draftField
      Layout.alignment: Qt.AlignHCenter
      Layout.preferredWidth: Math.min(root.availableWidth, 840)
      viewModel: root.viewModel
      field: root.field
      picking: root.picking
      xMetres: xInput.text
      yMetres: yInput.text
      onPointSelected: (fieldX, fieldY) => {
        xInput.text = fieldX
        yInput.text = fieldY
      }
    }
    Label {
      text: "请先核对实际对象许可。仅确认按钮会发送；实收标记见场地页，不能据此判断已读。"
      Layout.fillWidth: true
      color: "#526078"
      wrapMode: Text.Wrap
    }
  }
}
