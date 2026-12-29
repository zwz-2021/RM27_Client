import QtQuick
import QtQuick.Controls
import RM27.Client 1.0

FieldSurface {
  id: surface
  required property ClientViewModel viewModel
  property bool miniature: false
  property bool interactive: !miniature
  property var picked: null
  property bool drafting: false
  property string draftGlyph: ""
  property var radarRows: []
  readonly property int fieldView: viewModel.fieldView
  readonly property bool blue: fieldView === ClientViewModel.FieldBlue
  readonly property bool ready: blue || fieldView === ClientViewModel.FieldRed
  readonly property bool sentry: viewModel.commanderSeat
  readonly property var positionData: sentry ? viewModel.sentryMapMarker : viewModel.fieldPosition
  readonly property alias markerLayer: markers
  readonly property alias routeLayer: route
  signal pointSelected(var metres)
  color: "transparent"
  objectName: "fieldSurface"
  Accessible.id: objectName
  Accessible.role: Accessible.Graphic
  Accessible.name: fieldImage.visible ? headingText : message.text
  readonly property string headingText: (surface.blue ? "蓝方" : "红方") + "场地示意图"
  readonly property rect field: surface.ready ? surface.viewModel.fieldRect(width, height) : Qt.rect(0, 0, 0, 0)

  function projectMetres(metres)
  {
    if (!fieldImage.visible || metres == null) {
      return null
    }
    return surface.viewModel.fieldScreenPoint(width, height, metres)
  }

  FieldBackdrop {
    id: fieldImage
    objectName: "fieldImage"
    visible: surface.ready
    x: surface.field.x
    y: surface.field.y
    width: surface.field.width
    height: surface.field.height
    rotation: surface.blue ? 180 : 0
  }

  FieldRoute {
    id: route
    anchors.fill: parent
    visible: fieldImage.visible && surface.viewModel.fieldPathPoints.length > 0
    viewModel: surface.viewModel
    field: surface.field
    miniature: surface.miniature
  }

  RadarOverlay {
    anchors.fill: parent
    visible: fieldImage.visible && rows.length > 0
    viewModel: surface.viewModel
    rows: surface.radarRows
    blueView: surface.blue
    dpr: surface.dpr
    own: markers.ownPose.centre
    target: markers.targetPixel
    pick: markers.pickPixel
  }

  FieldMarkers {
    id: markers
    anchors.fill: parent
    dpr: surface.dpr
    miniature: surface.miniature
    blue: surface.blue
    sentry: surface.sentry
    robotId: surface.sentry ? (surface.viewModel.draftField.sentryId ?? 0) : surface.viewModel.configuredRobotId
    // 即使尺寸和视角未变，也要在位置读数更新后重新投影。
    ownPose: {
      if (!fieldImage.visible)
        return {}
      if (surface.sentry)
        return surface.positionData.u !== undefined
          ? surface.viewModel.fieldSentryMarker(surface.width, surface.height) : {}
      return surface.positionData.state !== undefined
        ? surface.viewModel.fieldMarker(surface.width, surface.height) : {}
    }
    targetPixel: surface.projectMetres(surface.viewModel.fieldMapClick.point)
    pickPixel: surface.projectMetres(surface.picked)
    drafting: surface.drafting
    draftGlyph: surface.draftGlyph
    glyphText: surface.viewModel.fieldMapClick.glyph || ""
  }

  TapHandler {
    enabled: surface.interactive && fieldImage.visible
    acceptedButtons: Qt.LeftButton
    onTapped: point => {
      surface.pointSelected(surface.viewModel.fieldMetresAt(surface.width, surface.height, point.position))
    }
  }

  Label {
    id: message
    objectName: "fieldMessage"
    Accessible.id: objectName
    visible: !surface.miniature && !fieldImage.visible
    anchors.centerIn: parent
    width: Math.max(0, parent.width - 40)
    horizontalAlignment: Text.AlignHCenter
    wrapMode: Text.Wrap
    font.pixelSize: 16
    color: "#dbe5f1"
    text: {
      if (!surface.viewModel.active) {
        return "数据源已停止，请在工作台启动"
      }
      if (surface.viewModel.fieldView === ClientViewModel.FieldUnmatched) {
        return "收到的身份缺失或不匹配，等待本机身份"
      }
      if (surface.viewModel.fieldView === ClientViewModel.FieldExpired) {
        return "本机身份已过期，等待重新同步"
      }
      return "等待本次连接的本机身份"
    }
  }
}
