# 接入 UI 数据与视频

正式 UI 有两个根窗口。先看 `apps/client/qml/ConnectionWindow.qml` 的选机交互，再看 `apps/client/qml/Main.qml` 的工作台。应用在 `apps/client/ClientApplication.cpp` 中持有对象，QML 借用。替换页面时保留根属性、标题与尺寸绑定，新增组件列入 `apps/client/client.qrc`。所有调用在 Qt 界面线程进行。

## 选机和重选

选机窗口只接收 `picker`。接口见 `apps/client/ConnectionPicker.h`。启动时预选正式、红方，未选对象。选机页没有可用的工作台、网络或控制器对象。

| 操作 | 接口与返回 | UI 要做什么 |
| --- | --- | --- |
| 列出对象 | 枚举 `picker.targets`，由 `libs/domain/ConnectionTarget.h` 提供显示名和映射 | 用列表下标，保留未选择状态。不要另外提供席位或编号输入框。 |
| 改环境、阵营、对象 | `picker.choose(simulation, blue, index)`，前两项为布尔值，下标从 0 起，-1 清空对象 | 用同序的 `targets` 和 `targetSeats` 显示对象及席位图。未选时 `picker.selection.defaults` 只供查看默认端点，选中后读 `access`、`readOnly`、`form`、`permissions` 和 `error`。`summary`、`endpoints` 仍提供完整文本。换对象后丢弃旧表单。 |
| 编辑 | `canEdit` 为真时固定当次 `selection` 副本，编辑 `form`，用当时的 `token` 调用 `picker.saveSettings(token, form)` | 空串表示保存成功，重新读取选择。非空时显示原因，保留输入。遇到外部改动须重新选择和核对。 |
| 恢复默认 | 用户确认后调用 `picker.resetSettings(token)`，返回值同保存 | 重置当前环境与编号的网络参数并清空许可。坏配置如允许重置也要确认，不能静默覆盖。 |
| 连接 | 仅在 `selection.ready` 且用户点击时调用 `picker.confirm()` | C++ 再核对设置版本。冲突显示 `selection.error`。成功才创建工作台并启动会话，实际连接进度从工作台读取。 |

编辑字段见 `qml/ConnectionSettings.qml`。传入完整的 `host`、`port`、`timeoutMs`（毫秒）、`bindAddress`、`videoPort`、`videoEnabled` 和 `actions`。端口和超时使用十进制文本。`optionalVideo` 为假时不要提供关闭视频的选项。`actions` 是本次要保留的全部操作键，空列表会清空登记。若非空，展示环境、编号和清单，用户明确确认后才在同一表单设置 `verified` 为真。保存位置和授权边界见[操作许可](../configs/Permissions.md)。

### 工作台对象何时失效

- 每次确认都会创建新的 `Workbench`。`loadWindow` 注入 `viewModel`、`displayMetrics`、`simulationVideo` 和 `controller`。仅重装席提供控制器，视频对象可为空。显示与隐藏组件不改变权限。
- 同一对象暂停用 `vm.stop()`，`vm.canStart` 为真时用 `vm.start()`。这两个调用保留已选环境、身份和工作台。掉线重连不需要另建窗口。按[操作流程](Operations.md#从核对到提交)清理过期输入。
- 换环境、阵营或对象用 `vm.disconnectAndReselect()`，等待重连或已经停止时也可调用。收到 `reselectionRequested` 立即放弃旧模型、画面、输入、请求号和确认框。停止页面定时器，解除对旧模型和视频接收端的引用。勿在全局单例中缓存这些对象。
- `ClientSession::retire()` 同步封住原会话的重启和发送入口。`bindReselection` 等点击回调返回后再销毁该工作台，显示原选机页，只保留环境和阵营。即使重选同一个编号，也须从新模型重新读取。两台步兵共用界面，各自拥有独立会话。

## 先接一个数据面板

将下例保存为同一 QML 模块下的组件，由父页面传入 `viewModel: root.viewModel`。以下用 `vm` 指代同一个 `ClientViewModel`。

```qml
import QtQuick
import QtQuick.Controls
import RM27.Client 1.0

Column {
  id: panel
  required property ClientViewModel viewModel
  readonly property ClientViewModel vm: viewModel
  readonly property var robot: vm.dynamicReading
  Label { text: panel.vm.seatText + " · " + panel.vm.connectionText }
  Label {
    text: {
      const r = panel.robot
      if (!r.available || !r.currentLife) {
        return r.stale ? "血量已过期" : "等待本次存活数据"
      }
      return r.currentHealth === undefined ? "未提供血量" : "血量 " + r.currentHealth
    }
  }
  Repeater {
    model: panel.vm.sessionNotices
    Label {
      required property var modelData
      text: modelData.text
      color: modelData.warning ? "#b42318" : "#344054"
      textFormat: Text.PlainText
    }
  }
}
```

- 在 Qt 界面线程使用。应用持有会话、展示模型、视频播放对象和控制器。QML 只借用这些对象，创建、销毁和线程调度交给 C++。读数、列表和操作结果均按值读取，更新由 `libs/presentation/ClientViewModel.h` 的 `Q_PROPERTY` 与 `NOTIFY` 驱动。用属性绑定跟随更新，勿把旧对象当成可写业务状态。
- 数值 0、布尔 false、缺字段和过期分别处理。`ReadingFields.h` 产生的读数包含 `received`、`stale`、`available` 和 `receivedAtMs`。未收到时间为 -1，单位为会话单调时钟毫秒。字段只在样本有效且实际提供时出现。64 位无符号整数按十进制串交付，避免在 JavaScript 中转为浮点后丢精度。
- 底部 `SessionBar.qml` 常显环境、席位和接入编号，无障碍名称沿用 `vm.modeText`、`vm.seatText`，身份来自 `vm.sessionReading` 的 `team`、`target`、`configuredRobotId`。后者来自选机。实收编号看 `reportedRobotId`，错号时它可能是最近拒收的编号，须同时显示 `identity`。启动错误用 `vm.startupError`，运行中停写原因用 `vm.logWriteError`，最近诊断用 `vm.diagnosticText`。

## 查数据

[三席接收清单](Subscriptions.md)可从 Topic 找到属性和本地时效。先看 `vm.sessionReading`，再针对页面读所需数据。`DeviceStrip.qml` 统计 `visibleTopicRows` 的获准回执，以保持显示不受逐条到达时间变化影响。图标只说明软件接收状态。`visibleTopicRows[].label` 是提示短名，`topic` 始终保留协议原名。自检和 `SessionWarning.qml` 共用 `DeviceStrip.subscriptionOrder`，只把订阅被拒或失败计入异常。以下属性均在展示模型上，相关源码在 `libs/presentation`。

| 需要的内容 | 读取方式 | 解释和修改位置 |
| --- | --- | --- |
| 连接和身份 | `vm.sessionReading`、`vm.topicStates` | `mode`、`seat`、`active`、`connection` 和 `subscriptionsReady` 分开判断。[部分订阅就绪](Subscriptions.md#从工作台判断数据有没有到)时仍能收数，按 `topicStates[].subscription` 判断单项结果。MQTT 另有 `configuredRobotId`、可选 `reportedRobotId`、`identity`、`typeMismatch`、`game`。身份状态有 `missing`、`missing_id`、`mismatch`、`stale`、`matched`。`identityReady` 仅表示连接、实收编号和类型可用于本机画面展示，不能代替操作许可。见 `ConnectionText.cpp`。 |
| 比赛时钟 | `vm.gameReading`、`vm.mechanismReading` | `currentRound`、`currentStage`、`isPaused` 和有符号 `stageElapsedSec`、`stageCountdownSec`。`currentStage` 有值时，`phase` 按阶段顺序为 `waiting`、`preparation`、`selfCheck`、`countdown`、`competition`、`settlement`，未知编号用 `unknown`。仅结算阶段提供实收 `resultText` 和 `endReasonText`，缺失不写入，平局显式为 0。机制 `timers` 中的 `id` 可重复，`seconds` 保留正负。见 `MatchReadings.cpp`。 |
| 双方状态与经济 | `vm.unitsReading`、`vm.logisticsReading` | 基地分己方和敌方，按 `alliedBlue` 映射到固定红左蓝右，`baseFullHealth` 为规则满值。前哨按固定红蓝。全局队列缺少各车实时上限，只列血量。`robotHealth` 和 `robotBullets` 是带 `robotId`、`value` 的表，弹量有符号。`remainingEconomy` 与 `totalEconomyObtained` 分开，不能从按钮点击本地扣款。 |
| 机器人 | `vm.staticReading`、`vm.dynamicReading`、`vm.injuryReading`、`vm.respawnReading` | `maxPowerWatts` 为瓦，`currentBufferEnergyJoules` 为焦耳。伤害按类别读取。击杀者原编号用 `killerId`，`killerText` 将显式 0 显示为未检测到。`reportsAlive`、`reportsDeath` 只代表静态明确存活、战亡，均为假时保留未知。检查 `currentLife` 后使用当前存活的动态数据。静态枚举文字由 `connectionText`、`fieldText`、`aliveText`、`shooterText`、`chassisText` 提供。每秒冷却与上次弹丸射速的短小数用 `cooldownText` 和 `lastFireRateText`。用 `currentHeatText` 显示实收热量小数，`heatAboveLimit` 缺失表示不能判定。单机 `remainingAmmo` 不取全局数组。复活进度、`canFreeRespawn` 和 `canPayForRespawn` 各自可缺。见 `RobotReadings.cpp`。 |
| 模块与自检 | `vm.moduleRows`、`vm.selfCheckRows` | 模块有 `field`、`applicable`、`state` 等。自检行用 `id`、`label`、`state`、`reason`、`text`。缺数据、不适用与设备异常含义不同。见 `ModuleStatusText.cpp`、`ReceiveSelfCheck.cpp`。 |
| 事件和判罚 | `vm.eventReading`、`vm.penaltyReading` | `history` 最近 5 条按接收顺序排列，`byId["5"]` 取该类别最近一条，`count` 为累计数。`sequence` 仅用于本地到达排序，跨会话去重仍需官方依据。见 `EventText.cpp`。 |
| 增益和透传 | `vm.buffReadings`、`vm.customByteReading` | 按类型字符串取增益，如 `["2"]`。`reportedSeconds` 为实收秒数，`estimatedSeconds` 是本地估计。字节块用 `hasData`、`dataBytes`、`data` 区分缺失和零长度。`data` 是二进制 QByteArray，未定义队内结构。 |
| 三席位置 | `vm.positionReading` | `robotId` 是实际归属，`xMetres`、`yMetres`、`zMetres` 为米，`yawDegrees` 正北为 0 度。画点需同时有 X、Y 且 `outsideField` 为假。`rejection` 和 `rejectedRobotId` 描述后到的拒收包，不能覆盖上一条有效值。见 `PositionText.cpp`。 |
| 步兵性能 | `vm.performanceReading` | `available` 只说明收到有效期内的报文。分别读取 `chassis` 和 `shooter`，缺项不从静态上限推断。只读，不提供性能提交。 |
| 重装图传操作 | `vm.techCoreReading`、`vm.draftContext` | `HeavyTasks.qml` 按席位创建。字段 `hasMatchClock` 只表示有可核对的本局比赛时钟。检卡、许可、可选难度和已装好分别核对。 |
| 地图 | `vm.fieldView`、`vm.fieldRadar`、`vm.fieldMapClick`、`vm.fieldPath`、`vm.fieldPathPoints` | 仅在 `ClientViewModel.FieldRed` 或 `ClientViewModel.FieldBlue` 下绘制。沿用 `FieldProjection.cpp` 和 `qml/components/FieldBoard.qml`，勿再次翻转坐标。大图由 `qml/pages/TacticalMap.qml` 保存本地点选，`fieldMetresAt()` 按控件内坐标反算，空值表示未命中。指挥席使用 `draftField.sentryId` 标明己方哨兵，`sentryMapMarker` 有效时以 `fieldSentryMarker(width, height)` 取图内逻辑像素和可选朝向。与接入编号分开，不使用步兵路径和雷达。实地标定后只需替换底图层 `FieldBackdrop.qml`。 |
| 分席状态 | `vm.performanceReading`、`vm.runeReading`、`vm.techCoreReading`、`vm.sentryReading`、`vm.sentryResultReading`、`vm.dartReading` | 按席位读取，先检查对应读数的时效、可选字段与提示。步兵只读 `runeReading`，`armCount` 是实收灯臂数，`sizeKnown` 表示本次激活大小可判，`scoreApplicable` 与 `validScore` 分别表示适用和有效。形状参见 `InfantryReadings.cpp`、`AssemblyReading.cpp`、`SentryReading.cpp`、`DartReading.cpp`。 |

### 重装装配的请求与实收

- `techCoreReading.selectionBlocks` 按 1～4 级排列。每项给出该档已知限制，空串仅表示可选。还要操作手核实并调用 `checkAssemblyOrder`，保存当时的 `draftContext`、前次请求号和等级，点击确认才调用 `submitAssemblyOrder`。提交时会话再次复核。
- `commandStates` 的每行可用 `deliveryText`、`observationText` 分列传输与业务状态。`businessText` 提供补充原因或延时说明，与观察状态相同时只显示一次。

- `vm.commandStates.assembly` 给出本机最近提交的 `requestId`、`operation`、`operationText` 和 `difficulty`。`delivery` 追踪 MQTT，`observation` 追踪观察状态。开始后看到运动或到位只说明观察到核心变化。确认或取消后，即使收到了“成功”，也不能直接将其归为本次成功。
- `vm.techCoreReading` 的 `position`、`putin`、`move`、`rotate` 来自核心报告。`motionReported` 表示正在运动或已到位，`opponentApplicable` 表示己方报告的最高可选难度为四级。没有本机难度时由操作手核实。只在适用时查看 `total`、`step`，不按本地时间倒推。`assemblyResultCode` 仅在实收有效事件 15 时存在，0 表示成功，1～8 的解释见 `assemblyResult`。`bufferEntry` 单独表示本局是否收到事件 14，`bufferEntryReported` 为显示这条历史通知的布尔值，不能据此计算撤离剩余秒数。通知不含本机请求编号，界面应分别展示本次请求和本局最近结果。

### 指挥席地图标记

[场地图](../apps/client/qml/pages/TacticalMap.qml)的浏览点只供本地查看。[标记草稿](../apps/client/qml/components/MarkEditor.qml)使用同一个 `fieldMetresAt` 反算场地米值。`mapTargetMarker(x, y)` 接收 X、Y 米值文本，返回的 `point` 用于主图投影，`u`、`v` 供图片局部坐标使用。输入越界、身份失效就返回空，界面不落点。点图、改值和放弃都不发送。

[许可与参数](../configs/Permissions.md#指挥标记)通过后，操作手确认一次才调用 `sendMapClick`。本地拒绝时保留原因，重新核对后再操作。`draftField.recipients` 给出当前己方地面编号，选择次序就是发送顺序。`draftField.opponents` 是可选对方地面编号，编号没有位置，不能据此落图。`draftField.icons` 仅列规则允许的字母，`label` 显示字母和编码，`glyph` 是要传给核对和发送接口的单个字母。`reviewMapDraft` 通过时取 `parameters.summary` 和 `parameters.recipientHex` 核对显示。用 `commandStates.mapClick.requestId` 识别同一请求，从同一行的 `parameters` 回看真正交接的字段，`fieldMapClick` 只读实际下行，不能用上行内容补齐。

### 指挥席飞镖

[右栏](../apps/client/qml/components/DartDesk.qml)读 `vm.dartReading`。使用 `gate`、`target` 和 `freshness` 展示，`gateCode` 和 `targetId` 只在可用时提供。门态 0 表示关闭，目标 0 保留未知。累计产生次数 `generatedCount` 可以为 0，缺失时未知，不能推算实际剩余。规则提示看 `vm.dartLimitsText`，本局最近命中和对方开闸通知看 `vm.dartNotices`。

指挥席 `vm.sessionReading.dartErrors` 按 `dartTarget`、`dartGate`、`dartLaunch` 读取本局操作前提，包含逐项许可与三项共用的等待反馈限制。空串仍需核对具体操作条件，缺键时不可确认。实收门态、目标、操作前提或会话变化后重新试选。

### 指挥席哨兵姿态

[姿态详情](../apps/client/qml/components/SentryPanel.qml)从 `sentryReading` 读取实收姿态、强化、弱化。仅在 `hasReport` 为真时有新鲜样本，缺项和未知值按对应字段显示。单项姿态效果由 `sentryEffectText` 判读，位置来自独立的 `sentryPositionText`。`weakenedAfterSeconds`、`poweredLimitSeconds`、`cooldownSeconds` 是规则中的秒数，不能用收包时间估算已用或剩余时间。

[切换核对](../apps/client/qml/components/SentryTimingReview.qml)用 `sentryCommands` 中的 `posture`、`poweredPosture` 区分姿态指令与强化目标。按指令号读 `sentryPostureChecks`，现场时长用整数毫秒，未知填空串。`sentryReading.localPostureCooldown` 只表示本机发送间隔未到，解除后仍需核实官方冷却。

### 指挥席哨兵方式

- `vm.commandStates.sentryMode` 只在本机提交后出现。`mode` 和 `modeLabel` 是上次提交的键和名称，另查 `delivery`、`observation` 和 `text`。同步相符记作 `observed`，不填结果码。拒订或观察超时为 `unknown`。换局、断线、身份失效清理请求。
- `vm.sentryReading.selectionWindow` 显示选择时段。`modeSelectionError` 非空时禁止选择，显示具体原因。`vm.sentryReading.modeReport` 独立取自性能同步字段 3。`state` 可为 `unavailable`、`denied`、`waiting`、`expired`、`missing`、`unknown` 或 `received`，`text` 给出说明。原码 `code` 缺项时无此键。自动 `0` 对应 `mode=automatic`，半自动 `1` 对应 `semiAutomatic`，其余方式键为空。
- `sameRound` 表示收包和查看时可核实同一正局号。`includesPerformance` 表示同包出现地面性能字段。只有本局、方式明确且不含地面性能时，`comparableMode` 才可用于核对。此时 `surchargeCoins` 为每次干预的附加费估计，自动 50，半自动 0。没有这一键时不能默认零。实际生效、扣费和请求来源仍须现场核实。
- 赛中干预读取 `vm.sentryReading.interventionError`。非空时仍可看费用，不能确认干预。空串表示当前身份、独立的 `sentryControl` 许可和比赛阶段允许继续核对。指令从 `vm.sentryCommands` 主动选择，不预选第一个或某种姿态。[费用对照](../apps/client/qml/components/SentryFees.qml)只使用 `sentrySurcharge`、`sentryAmmoTotals` 和 `sentryHealTotal`，不创建草稿。确认后再调用[干预接口](../configs/Permissions.md#哨兵干预)，按指令编号从 `vm.sentryCommandStates` 查本机请求。

## 接入图传

根窗口沿用 `simulationVideo` 这个属性名，两种连接配置共用 `VideoPlayback`。在 `Main.qml` 中导入 `"components"` 后可以直接复用下例。父布局给加载器分配非零宽高。

```qml
Loader {
  anchors.fill: parent
  active: root.simulationVideo !== null && root.viewModel.videoReception
  sourceComponent: SimulationVideoPreview {
    simulationVideo: root.simulationVideo
    sourceLabel: root.simulationVideo.sourceLabel
  }
}
```

- `pages/BattlePage.qml` 承载公共赛场。`components/MatchClock.qml` 只格式化实收秒数。图传参考 `SimulationVideoPreview.qml`。用一个 `VideoOutput`，等比显示，将 `output.videoSink` 绑定给播放对象的 `videoSink`。控件拥有接收端，播放对象持弱引用。切页保留控件可以维持交付统计。控件销毁后解绑，重挂同一帧不会算作新帧。
- 解码在后台进行，交付在 UI 线程。`hasFrame` 表示当前接收段已有帧，`stale` 表示旧画面，`statusText` 只作说明。身份失效先撤下画面，新身份或换局后等新的控件交付。切勿用画面仍存在来判定机器人在线。
- 需要诊断时主动调用 `vm.videoReading()`，方法返回当前副本，调用本身不写文件。`available` 表明可以采样。依次看 `udp`、`assembly`、`decode`、`delivery`。后者为 `detached`、`waiting`、`fresh` 或 `stale`。`lastFrameAgeMs` 是距完成组帧的毫秒数，可缺。交付计数表示新帧到达控件，无法据此量出屏幕刷新率或端到端时延。
- `vm.saveDiagnosticSnapshot()` 异步保存到 `vm.logPath` 同目录的 `link-snapshot.json`。写入中忽略重复请求，观察 `vm.snapshotSaving`、`vm.snapshotSaveFailed` 和 `vm.snapshotSaveFeedback`。失败标志随下一次保存开始复位，反馈提供进度、路径或失败原因。保存将替换上一次快照，需保留多份时先复制旧文件。快照字段由 `apps/client/LinkDiagnostics.cpp` 的白名单决定。
- `vm.saveLinkSeries()` 与单次快照共用忙状态及反馈。文件 `link-series.json`（最多 256 KiB）记录版本、视频启用状态及 6 份脱敏状态。按 `samples[].offset_ms`（采集开始后的实际单调毫秒）查看各段计数和时效。主动停源会取消尚未完成的采样，重连后计数可能重置。不能用它还原视频。
