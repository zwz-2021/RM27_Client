# 三席接收清单

选机后程序按席位和接入编号申请订阅。红方步兵 1 用 3、步兵 2 用 4，重装用 1，指挥用 6。蓝方各加 100。协议还能识别 5 和 105，选机页只列两台步兵。指挥席连接用空中编号，查看己方哨兵时目标编号为 7 或 107。接入编号、实收静态身份和报文对象分别核对。

下表适用于 `official` 和 `simulation`。客户端向服务器申请 QoS 1，按每项 SUBACK 记录实际结果。表中“收”表示客户端申请订阅，服务器实际分发与席位授权须在现场核实。步兵全程只读。重装和指挥的发送条件另见[操作许可](../configs/Permissions.md)。

| MQTT Topic | 步兵 19 | 重装 15 | 指挥 19 | 本机时效 | 用途与 ClientViewModel 入口 |
| --- | --- | --- | --- | --- | --- |
| `GameStatus` | 收 | 收 | 收 | 1 秒 | 局次、阶段与比赛时间 `gameReading` |
| `GlobalUnitStatus` | 收 | 收 | 收 | 3 秒 | 全局单位 `unitsReading` |
| `GlobalLogisticsStatus` | 收 | 收 | 收 | 3 秒 | 经济与后勤 `logisticsReading` |
| `GlobalSpecialMechanism` | 收 | 收 | 收 | 3 秒 | 特殊机制 `mechanismReading` |
| `RobotStaticStatus` | 收 | 收 | 收 | 3 秒 | 实收身份和静态属性 `staticReading` |
| `RobotDynamicStatus` | 收 | 收 | 收 | 1 秒 | 血量、热量、弹量等 `dynamicReading` |
| `RobotModuleStatus` | 收 | 收 | 收 | 3 秒 | 模块状态 `moduleRows` |
| `RobotInjuryStat` | 收 | 收 | 收 | 3 秒 | 受伤统计 `injuryReading` |
| `RobotRespawnStatus` | 收 | 收 | 收 | 3 秒 | 复活进度 `respawnReading` |
| `Event` | 收 | 收 | 收 | 触发 | 事件历史与各类最近一次通知 `eventReading` |
| `Buff` | 收 | 收 | 收 | 3 秒 | 按类型独立更新 `buffReadings` |
| `PenaltyInfo` | 收 | 收 | 收 | 触发 | 判罚通知 `penaltyReading` |
| `CustomByteBlock` | 收 | 收 | 收 | 1 秒 | 队内原始字节 `customByteReading` |
| `RobotPosition` | 收 | 收 | 收 | 3 秒 | `positionReading`，步兵和重装为本机，指挥为己方哨兵 |
| `RobotPathPlanInfo` | 收 | — | — | 触发 | 路径与坐标点 `fieldPath`、`fieldPathPoints` |
| `MapClickInfo` | 收 | — | 收 | 触发 | 实收标记 `fieldMapClick`，单独保留本地草稿 |
| `RadarInfoToClient` | 收 | — | — | 触发 | 雷达目标 `fieldRadar` |
| `RuneStatusSync` | 收 | — | — | 3 秒 | 能量机关 `runeReading` |
| `RobotPerformanceSelectionSync` | 收 | — | 收 | 3 秒 | 步兵只读性能 `performanceReading`，指挥读取哨兵方式 `sentryReading.modeReport` |
| `TechCoreMotionStateSync` | — | 收 | — | 3 秒 | 科技核心运动 `techCoreReading` |
| `SentryStatusSync` | — | — | 收 | 3 秒 | 哨兵姿态与状态 `sentryReading` |
| `SentryCtrlResult` | — | — | 收 | 触发 | 干预结果 `sentryResultReading` |
| `DartSelectTargetStatusSync` | — | — | 收 | 3 秒 | 飞镖闸门与选定目标 `dartReading` |

## 从工作台判断数据有没有到

**部分订阅就绪** 表示本次订阅回执已收齐，至少一个主题获准，另有主题被服务器拒绝（`SUBACK 0x80`）。客户端保持原连接，继续按到达顺序交付获准消息。被拒主题在回执前暂存的消息和后续消息都会丢弃。在“运行信息”查看获准数量和被拒主题，操作手可以据此核对编号与服务器配置。

此时 `sessionReading.subscriptionsReady` 为 `true`，MQTT 自检行的 `state` 为 `partial`。逐项查看 `topicStates`。若拒绝的是 `RobotStaticStatus`，比赛状态仍可更新，依赖匹配身份的读数和操作仍须等待。全部被拒、确认超时、异常回执或断线时仍会自动重连。服务器调整权限后可停止再启动数据源，重新申请本席位订阅。

1. 查看运行信息中的连接地址和编号。用 `sessionReading` 分开判断连接、订阅就绪、实收身份及本局数据状态。换环境后核对该环境下本机登记的许可。
2. 工作台读取 `visibleTopicRows`。按 `topic` 检索，`subscription` 可能是 `unconfirmed`、`pending`、`granted`、`denied`、`failed`。仅 `granted` 带 `grantedQos`，值为 0 也有效。不要依赖行号。
3. 用 `received` 与 `stale` 区分未收到、过期和可用。需要到达时间时取 `topicStates` 的 `receivedAtMs`，单位为本次会话的单调时钟毫秒。表中秒数为客户端有效期，从收到报文起算，含排队时间，到期即失效。协议发送频率另计。
4. 触发类按实收内容更新，不按周期判停。查看时间与上下文后再解释旧通知。身份变化、换局和断线会清理相关读数。重连后重新订阅，等待新的匹配身份和必要数据。读到一条消息也不能推断操作已获准。

## 在一台电脑上核对两个接收窗口

在支持按 CONNECT 编号分发的模拟器上，两个窗口可选不同对象并连接同一个 MQTT 端口。例如分别选模拟红方步兵 1 和模拟蓝方步兵 2，在「运行信息」核对接入和实收分别为 3 和 104。两边各订阅 19 项，各自只显示对应样本的本机血量。身份不符时先核对模拟端分发，不改客户端身份来迁就错包。

使用外部通用 Broker 时，相同主题的样本可能广播给所有订阅者。请把独立样本放到分开的服务端口。UDP 图传还需单独的本机监听地址或端口，MQTT 分路不能分开同一条 UDP 视频流。

## 源码定位

- 主题、队列和订阅回执在 `libs/transport/MqttTopics.h` 与 `MqttConnection.cpp`。分席筛选见 `libs/domain/PositionAccess.h`。
- 过期与失效处理在 `libs/application/SampleFreshness.h`、`SampleFreshness.cpp`，展示清单在 `SessionTopics.h` 和 `libs/presentation/TopicRows.cpp`。
- 图传另走 UDP。用 `sessionReading.videoReception` 判断配置是否启用，用 `videoReading()` 查看实际接收、组帧、解码和交付。
