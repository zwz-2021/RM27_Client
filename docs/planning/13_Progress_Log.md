# 13 开发进度与检查记录

从[开发入口](README.md)选择下一小步。这里维护当前进度和历次实测记录。[06 开发路线](06_Development_Roadmap.md)、[07 任务表](07_Task_Backlog.md)、[08 验收](08_Test_and_Acceptance.md)分别说明实施顺序、任务范围和通过条件。[09 问题记录](09_Open_Questions.md)维护协议待确认事项和已有用户说明。

## 当前程序进度

截至 2026-11-23，已完成S5 / T-080“步兵本机接收自检”切片：正常客户端运行信息页逐项展示MQTT、匹配静态身份、模块、UDP、组帧和解码的当前状态与原因，区别未收到、异常、过期、不适用和未验证。两版构建、各12项CTest、两版正常Qt闭环及单/双列布局通过；完整模块在线仍不代表现场合格。REQ-021已有本地闭环保持，REQ-080从未实现更新为部分完成，控制源、其他席位和官方/机器人/现场自检仍未完成或未验证。当时需求合计6项已完成、33项部分完成、41项未实现。

2026-11-25 按 P-003 最新说明调整当前判定：类型必须与去阵营 ID 一致，现有类型10/11未知例外及对应检查尚未适配，REQ-008由已完成改为部分完成；此前实施与检查证据仍按原范围有效。当时合计 **5项已完成、34项部分完成、41项未实现**。该次 P-003 说明只修改文档。

2026-11-25 P-002 指定修正已完成：己方弹量已同步为红 `[1,3,4,7]`、蓝 `[101,103,104,107]` 四项，两版构建、离线及真实 Qt MQTT 专项通过，真实浏览器输入与报文核对通过。完整 MQTT 回归的窗口焦点超时单独保留，官方设备未验证；详见 [P-002](09_Open_Questions.md#p-002全队弹量数组对应关系) 和下方本次记录。REQ-017 整体仍为部分完成，本次不推进 T-022 或其他问题。

2026-11-29 P-006 参数契约切片已实施：读取 RM26 客户端后，补入 `CommonCommand` 共享定义、独立编码/解析和命名构造，模拟器 MQTT/SocketIO 采用相同参数约定。P-006 的参数编码缺口标为已解决；完整兑换/复活/补给 UI、发送调度、费用与状态闭环及 RM27 官方现场仍按原任务分别验收，需求整体状态和下一小步不因本切片改变。详细检查见下方本次记录。

2026-12-02 S6 / T-022 已完成本机软件验收。步兵工作台接收并独立显示本次存活的累计受伤、八个分类与击杀者。模拟器实际网页、MQTT 抓包与正常 Qt 窗口闭环通过，官方席位和机器人现场未验证。11 月 25 日遗留的失焦回归已复验通过，详见下方本轮记录。

2026-12-03 S6 / T-023 完成步兵只读复活状态的本机验收。在真实 Qt 工作台可区分六项报文原值和静态存活状态，已通过网页、MQTT 与 Qt 实际窗口联测。REQ-023 仍有操作席动作条件和现场验证。

2026-12-03 S6 / T-024 完成步兵工作台全局特殊机制计时的本机软件验收。真实网页保存的六项有符号秒数已按报文顺序到达红、蓝步兵窗口，过期、恢复、有效空包与错误长度均有独立观察。官方席位与机器人现场仍待验证。

2026-12-03 S6 / T-025 已接入步兵工作台的前哨阵地通知，覆盖事件 5、6。其余 14 类事件、完整历史和现场验收仍待后续完成。

2026-12-03 S6 / T-025 基地阵地通知通过本机网页、MQTT 与 Qt 工作台联测。步兵可分别查看本局最近一次基地变化和前哨变化。当时已接入 16 类中的 4 类（5–8）。[基地验收记录](#2026-12-03-t-025-步兵工作台基地阵地控制变化)

2026-12-03 S6 / T-025 已通过小、大能量机关已激活通知的本机软件验收。步兵可同时查看本局最近一次机关激活、前哨变化和基地变化。已接入 16 类中的 5 类（4–8），REQ-025 整体部分完成。[本轮验收记录](#2026-12-03-t-025-步兵工作台能量机关已激活通知)

2026-12-03 S6 / T-025 已接入大能量机关成功结果（事件 3）。工作台将成功灯臂数和平均环数作为一份结果显示，并独立保留机关大小、前哨及基地各自最近一次通知。事件 3–8 共 6 类已通过本机软件验收。[本轮验收记录](#2026-12-03-t-025-步兵工作台大能量机关成功激活结果)

2026-12-03 S6 / T-025 已接入前哨站被摧毁通知（事件 2）。步兵可同时看到被摧毁的前哨颜色和最近一次阵地控制变化。事件 2–8 共 7 类通过本机软件验收，REQ-025 整体仍为部分完成。[本轮验收记录](#2026-12-03-t-025-步兵前哨站被摧毁通知)

2026-12-03 S6 / T-025 已接入对方前哨站停转（事件 12）。红 3、蓝 103 都已通过网页到只读步兵工作台的本机联测，停转和摧毁分行显示。现已接入 16 类中的 8 类。[验收记录](#2026-12-03-t-025-步兵对方前哨站停转通知)

2026-12-03 S6 / T-025 增加本局最近五条前哨通知。停转（12）和摧毁（2）按本机收到的先后排列。红、蓝步兵席已通过真实网页、Broker 和工作台联测。已显示的事件种类仍为 8/16。[本轮验收记录](#2026-12-03-t-025-步兵本局最近五条前哨通知)

2026-12-03 S6 / T-025 已将红、蓝前哨阵地控制变化加入本局五条历史。红 3、蓝 103 均通过网页至 Qt 的检验。历史现涵盖事件 2、5、6、12；已接入事件种类仍为 8/16。[本轮验收记录](#2026-12-03-t-025-前哨阵地控制变化加入本局历史)

2026-12-04 S6 / T-025 将红、蓝基地阵地控制变化（7、8）加入步兵的本局历史。历史涵盖事件 2、5–8、12 共六类。工作台已接入的事件仍为 8/16，REQ-025 整体部分完成。[本轮记录](#2026-12-04-t-025-基地阵地控制变化加入本局历史)

2026-12-04 S6 / T-025 将小、大能量机关已激活（4）加入同一份历史。红 3、蓝 103 的真实工作台已通过混排、淘汰、独立最近值及换局重填检查。历史覆盖 7 类（2、4–8、12），工作台已接入 8/16 类。[本轮记录](#2026-12-04-t-025-能量机关已激活通知加入本局历史)

2026-12-04 S6 / T-025 已将大机关成功成绩（3）加入本局五条历史。红 3、蓝 103 均在真实网页和 Qt 窗口核对了成绩、机关大小和显示次序。步兵当前已展示的 8 类事件（2–8、12）均可进入历史，REQ-025 整体部分完成。[本轮记录](#2026-12-04-t-025-大机关成绩加入本局历史)

2026-12-04 S6 / T-025 完成大机关成绩已提交、激活提交失败时的网页重试。红 3、蓝 103 均在真实工作台看到原值只补一条激活，换局后旧重试失效。REQ-025 已接入 8/16 类，整体部分完成。[本轮记录](#2026-12-04-t-025-大机关成绩已提交时的网页重试)

2026-12-04 S6 / T-025 大机关成绩首次提交失败后可以改分重试。红 3、蓝 103 均已从网页操作至真实工作台验收，失败、改分完成、再次完成分别发出 0、2、0 条事件。本轮覆盖已有事件的失败恢复，REQ-025 仍为 8/16 类、部分完成。[本轮记录](#2026-12-04-t-025-大机关成绩首次提交失败后改分重试)

2026-12-04 S6 / T-025 已接入比赛淘汰通知。红 3、蓝 103 均通过网页到 Qt 的本机验收，工作台现可显示 16 类事件中的 9 类（1–8、12），均进入本局五条历史。REQ-025 整体仍为部分完成。[验收记录](#2026-12-04-t-025-步兵比赛淘汰通知)

2026-12-04 S6 / T-025 已接入装配结果（15）。红 3 和蓝 103 在真实网页与工作台逐项核对了九种结果。最近一次装配结果和本局最近五条同时可见，异常报文保留有效记录。工作台已接入 10/16 类赛事通知，REQ-025 整体部分完成。[验收记录](#2026-12-04-t-025-步兵装配结果通知)

2026-12-05 S6 / T-025 已接入“重装战亡临时激活，进入强制退出缓冲期”（14）。红 3、蓝 103 真实网页至 Qt 检查通过，进入和到期结果独立保留；修复旧网页名称和科技核心状态误发。当前工作台可展示 11/16 类事件，REQ-025 整体部分完成。[本轮记录](#2026-12-05-t-025-重装进入强制退出缓冲通知)

2026-12-06 S6 / T-025 已接入对方基地护甲展开（13）。红3显示蓝方、蓝103显示红方，真实网页、MQTT与Qt闭环通过。重复设置不重发，失败可重试，展开通知与基地阵地变化独立保存。现已接入12/16类事件，REQ-025整体仍部分完成。[本轮记录](#2026-12-06-t-025-对方基地护甲展开通知)

2026-12-06 S6 / T-025 已接入重装模块安装成功通知（16）。步兵工作台同时显示独立最近值和本局历史，红 3、蓝 103 的本机网页到 Qt 闭环通过。当前覆盖 13/16 类，REQ-025 仍为部分完成。[本轮记录](#2026-12-06-t-025-重装模块安装成功通知)

## 下一小步

**S6 / REQ-025 / T-025 / AT-025，接入事件 10“对方飞镖闸门开启”的步兵只读通知。** 依据固定通信 §2.2.7 核对无参数报文、对方归属及与闸门周期状态的边界。复用 `Event`、T-015 身份和局次清理，补齐模拟器明确触发、失败反馈、工作台独立最近值和五条历史，红 3、蓝 103 分别验收，并验证换局清理。实际闸门操作、控制权限与其他事件继续按各自任务实施。

## 当前需求状态

状态按 [02 需求](02_Requirements.md) 的完整范围判定。80 项包含 76 项 P0/P1 和 4 项可选增强。2026-11-02 初始统计为 4/19/57，11-04 为 4/24/52，11-14 为 4/25/51。11-15 步兵只读席位切片后为 4/27/49，T-052 后为 5/28/47，T-053 本机组帧后为 5/29/46，T-054 本机解码后为 5/30/45，T-055 本机画面显示后为 5/31/44。REQ-056 的本机缺片、缺解码起点、连续缺片及完整首帧分片倒序恢复切片通过，整项部分完成。T-021后为6/32/42；T-080步兵本机接收自检切片后为6/33/41。2026-11-25按P-003最新要求将REQ-008调整为部分完成，当时为 5/34/41。2026-12-02 REQ-022 完成本机软件范围，当时为 6/34/40。2026-12-03 REQ-023 步兵只读段通过后，当时为 6/35/39。REQ-024 按 AT-024 本机软件范围完成后为 7/35/38。T-025 接入重装模块安装成功通知后，已覆盖 16 类中的 13 类，当前为 **7 项已完成、36 项部分完成、37 项未实现**。

| 需求 | 名称 | 当前状态 |
| --- | --- | --- |
| REQ-001 | Windows独立开发启动 | 已完成 |
| REQ-002 | 连接与运行配置 | 部分完成 |
| REQ-003 | 会话启动停止和资源回收 | 部分完成 |
| REQ-004 | 基础运行日志 | 已完成 |
| REQ-005 | 可重复依赖与生成工具 | 部分完成 |
| REQ-006 | 全部消息契约与编解码 | 部分完成 |
| REQ-007 | 边界合法性及坏包隔离 | 部分完成 |
| REQ-008 | 2027角色及ID解释 | 部分完成（P-003最新规则待补齐） |
| REQ-009 | 正式连接和身份配置 | 部分完成 |
| REQ-010 | 精确订阅与就绪状态 | 部分完成 |
| REQ-011 | 收包到领域数据链 | 部分完成 |
| REQ-012 | 命令发布与发送调度 | 部分完成 |
| REQ-013 | 掉线重连重订阅 | 部分完成 |
| REQ-014 | 按消息数据新鲜度 | 部分完成 |
| REQ-015 | 统一状态、回退与局间清理 | 部分完成 |
| REQ-016 | 阶段时间比分与结算 | 部分完成 |
| REQ-017 | 基地前哨全队血量控制度 | 部分完成 |
| REQ-018 | 经济科技和加密等级 | 部分完成 |
| REQ-019 | 静态状态和性能上限 | 部分完成 |
| REQ-020 | 动态资源与远程许可 | 部分完成 |
| REQ-021 | 模块在线与42mm安装权限 | 已完成 |
| REQ-022 | 单次存活受伤统计 | 已完成（本机 AT-022；官方设备与实机未验证） |
| REQ-023 | 复活资格费用读条 | 部分完成（步兵只读通过；操作席与现场待验） |
| REQ-024 | 全局特殊机制计时 | 已完成（步兵本机 AT-024，官方设备与实机未验证） |
| REQ-025 | 16类全局事件 | 部分完成（事件 1–8、12–16 共 13 类可进入本局五条历史。事件 16 的独立最近值和红蓝席闭环通过。剩余 9/10/11、通用去重及官方现场继续验收） |
| REQ-026 | 增益及有效期 | 未实现 |
| REQ-027 | 判罚与违规状态 | 未实现 |
| REQ-028 | 遮挡与限制范围 | 未实现 |
| REQ-029 | 步兵性能选择结果的只读同步 | 未实现 |
| REQ-030 | 普通17/42mm允许量兑换 | 未实现 |
| REQ-031 | 免费读条复活确认 | 未实现 |
| REQ-032 | 付费立即复活 | 未实现 |
| REQ-033 | 远程兑换允许发弹量 | 未实现 |
| REQ-034 | 远程兑换血量 | 未实现 |
| REQ-035 | 动作条件、限频和结果状态 | 部分完成 |
| REQ-036 | 键鼠协议契约及席位边界 | 未实现 |
| REQ-037 | 失焦、断线和受限输入清理 | 未实现 |
| REQ-038 | 重装控制器与60字节上行通道 | 未实现 |
| REQ-039 | 300字节下行通道 | 未实现 |
| REQ-040 | 位置原值与归属 | 未实现 |
| REQ-041 | 相对起点路径 | 未实现 |
| REQ-042 | 标记接收 | 未实现 |
| REQ-043 | 地图标记与发送 | 未实现 |
| REQ-044 | 雷达位置与特殊标识 | 未实现 |
| REQ-045 | 坐标边界与红蓝视角 | 未实现 |
| REQ-046 | 装配开始、确认、取消和结果 | 未实现 |
| REQ-047 | 科技核心步骤状态 | 未实现 |
| REQ-048 | 能量机关状态与激活消息契约 | 未实现 |
| REQ-049 | 控制方式与姿态显示 | 未实现 |
| REQ-050 | 指挥干预与明确结果 | 未实现 |
| REQ-051 | 目标闸门确认发射 | 未实现 |
| REQ-052 | UDP收包与大端头校验 | 已完成 |
| REQ-053 | 有界分片重组 | 部分完成 |
| REQ-054 | HEVC连续解码 | 部分完成 |
| REQ-055 | Qt Quick视频显示 | 部分完成 |
| REQ-056 | 丢包断流解码恢复 | 部分完成 |
| REQ-057 | 逐角色正式工作台 | 部分完成 |
| REQ-058 | 连接身份与运行来源可见 | 部分完成 |
| REQ-059 | 阶段告警和弹窗仲裁 | 未实现 |
| REQ-060 | 显示适配、焦点与操作体验 | 部分完成 |
| REQ-061 | 独立服务与生命周期 | 已完成 |
| REQ-062 | 协议状态命令网页同步迁移 | 部分完成 |
| REQ-063 | 独立协议契约与字节样本 | 部分完成 |
| REQ-064 | 真实Broker端到端场景 | 部分完成 |
| REQ-065 | 异常和故障注入 | 部分完成 |
| REQ-066 | 并发负载和稳定运行 | 未实现 |
| REQ-067 | 链路指标与故障定位 | 部分完成 |
| REQ-068 | 有界录包与诊断导出 | 未实现 |
| REQ-069 | Windows Release发行包 | 未实现 |
| REQ-070 | 目标Windows电脑验收 | 未实现 |
| REQ-071 | 官方接口和操作端身份验证 | 未实现 |
| REQ-072 | 机器人全流程与现场演练 | 未实现 |
| REQ-073 | 信息、设备与现场使用边界 | 部分完成 |
| REQ-074 | 可追溯文档和小任务记录 | 部分完成 |
| REQ-075 | 稳定版本与现场回退 | 未实现 |
| REQ-076 | 用户数据回放 | 未实现 |
| REQ-077 | 战术资源分析与预测 | 未实现 |
| REQ-078 | AI视觉与AR辅助 | 未实现 |
| REQ-079 | 语音提示与视觉主题 | 未实现 |
| REQ-080 | 模块与链路自检清单 | 部分完成 |

## 每轮怎么记

每次小任务结束，更新上表涉及的需求及状态汇总，并在下节顶部添加一条日期记录。任务范围或验收条件有变化时更新 07 或 08，协议问题及用户处理说明集中在 09。补充后续证据时以新条目记录，保留旧验证日期及适用范围。

```markdown
### YYYY-MM-DD：小任务名称

- 范围与改动（REQ / T / AT）
- 启动或复现步骤，预期看到的结果
- 实际检查的命令、场景、结果及证据位置
- 未完成、待确认或现场未验证项（关联 P 编号）
- 下一小步
```

## 历次记录

### 2026-12-06 T-025 重装模块安装成功通知

- **目标与依赖**　完成 S6 / REQ-025 / T-025 / AT-025 的事件 16 步兵只读切片。依赖现有 `Event` 订阅、T-015 的身份核验和局次清理，以及本局五条历史。整项 REQ-025 仍部分完成，覆盖 13/16 类。需求合计保持 7 项完成、36 项部分完成、37 项未实现。
- **依据**　固定通信 PDF48 表 2-1、PDF58–59 §2.2.7 定义服务器触发下行、最高 QoS 1、事件编号 `optional int32` 第 1 字段及可选字符串第 2 字段。接受 `08 10` 与 `08 10 12 00`，保留是否出现参数的差别。规则 PDF29、109 与通信 PDF63–64 分别用于核对赛事信息接收范围、裁判认定和模块状态的区别。四份 PDF 的指纹与上轮一致。[原文核对](../../logs/t025-module-installation/source-audit.txt)
- **改动**　网页“全局事件通知”新增事件 16，明确触发一次发送一条非保留消息，失败可重试。Qt 同时显示独立最近值和最近五条历史。有效通知静默期间保留，身份错配、换局、断线和停止时清空。安装权限和测速模块在线状态独立，通知文本不含阵营及机器人编号。
- **启动及预期**　两个 PowerShell 分别运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3` 和 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。真实网页选择事件 16 并触发，工作台向下滚动到比赛状态与事件列表，最近一次重装安装 42 mm 模块和历史末行应出现成功通知。换局清空，蓝 103 显示相同文字。[完整手测](../../simulator/scripts/README.md#手测重装模块安装成功通知t-025)
- **L1 独立契约与状态**　Release 构建和 `scripts/check-basic-data.ps1 -Configuration Release -SkipBuild` 通过。独立样本覆盖省略、空串、未定义非空、混合线型及截断；原始检查发现 Protobuf 将错误类型保留为未知字段，补入事件 16 的参数类型校验后复验通过。C++ 会话检查覆盖模块状态隔离、合法通知、坏包保留、独立最近值、历史容量及清理。[首次失败](../../logs/t025-module-installation/workspace-basic-first.log) · [最终构建](../../logs/t025-module-installation/workspace-final-build.log) · [基础检查](../../logs/t025-module-installation/workspace-basic.log)
- **L2 模拟器/服务**　事件专项 19/19、模块状态专项 8/8，综合冒烟通过。AMQTT 实收省略参数的 `08 10`、非保留 QoS 0，过期局次、断线、队列拒绝等失败后可按实际状态重试。独立确认模块权限和测速状态变化不生成安装成功通知。真实 `start.ps1`、`check.ps1 -Runtime`、`stop.ps1` 和网页检查通过，本轮模拟器和 AMQTT 均已退出，8000/3333 无监听。[事件专项](../../logs/t025-module-installation/simulator-event-final.log) · [模块专项](../../logs/t025-module-installation/simulator-module-status.log) · [综合冒烟](../../logs/t025-module-installation/delivery-smoke.log) · [正常启停](../../logs/t025-module-installation/manual-launch.log)
- **L3 真实网页到 Qt**　实际运行 `tests/check_module_installation.py --configuration Release`，红 3、蓝 103 经 Edge、模拟器、AMQTT 进入真实工作台。18 条网页模拟事件均为 QoS 0、非保留，其中 6 条为事件 16。两次受控发送失败均无发包，重试各收到一条。六次步兵连接按 QoS 1 订阅 `Event`，业务发布为零。检查了混排、历史挤出后的独立最近值、带错类型参数的坏包、显式空串、换局、错身份、重连和停止。[双席结果](../../logs/t025-module-installation/workspace-qt-final/summary.json) · [Broker 报文](../../logs/t025-module-installation/workspace-qt-final/broker.json)
- **复核与规划**　正式交付差异隔离开工前的 26 项已有修改，仅纳入事件 16、相关验收和手测。更新 03、07、08、09、12、13，保留 02/07/08 历史审计状态。工作区和独立交付目录分别通过 13/13、12/12 项 CTest，数量差来自开工前已有的 CommonCommand 检查。独立交付版的基础协议及最终网页至 Qt 双席复验也通过。网页选项根据实测截图缩短为“42 mm 已安装”，完整含义在选项下方显示。[工作区 CTest](../../logs/t025-module-installation/workspace-ctest.log) · [独立版构建](../../logs/t025-module-installation/delivery-build.log) · [独立版 CTest](../../logs/t025-module-installation/delivery-ctest.log) · [独立版基础检查](../../logs/t025-module-installation/delivery-basic.log) · [独立版双席复验](../../logs/t025-module-installation/delivery-qt/summary.json) · [原有修改保留核对](../../logs/t025-module-installation/preservation.json)
- **L4、问题与剩余**　官方设备、获准席位实际分发和机器人实机仍未验证。涉及 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)、[P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos)。新建 [P-010](09_Open_Questions.md#p-010重装模块安装成功通知的可选参数) 记录非空值的编码缺口。P-001/002/003 未涉及。剩余事件 9、10、11、通用去重和现场验收。下一小步是事件 10 的只读通知。

### 2026-12-06 T-025 对方基地护甲展开通知

- **目标和依赖**　完成S6 / REQ-025 / T-025 / AT-025事件13只读闭环。依赖现有Event接收、T-015身份/局次清理及五条历史，不依赖完整基地、堡垒或飞镖业务。REQ-025现为12/16类、整体部分完成，需求合计仍7项已完成、36项部分完成、37项未实现。
- **依据**　固定通信PDF48、58–59规定服务器触发下行、最高QoS1，字段1 optional int32、字段2 optional string，13明确“对方基地护甲展开（无参数）”。PDF56基地状态2表示护甲展开；规则PDF108/112的堡垒及飞镖展开条件只作语义核对，本轮不自动推演。省略/空串字节为 `080d` / `080d1200`，不补造ID、时间、序号或冷却；四份PDF未改。[原文和指纹](../../logs/t025-base-armor/source-audit.txt)
- **实际改动**　新增工作台独立护甲通知和五条历史项，红3见蓝方、蓝103见红方；坏包保留有效值，静默不使触发通知过期，身份不符、换局、断线及停止清空。模拟器明确选择基地状态，只有对方由非展开改为展开才发送，重复设置不发，失败不提交状态、允许重试。换局重置人工状态，旧局/旧身份操作拒绝；修复护甲按钮夹带旧shield值的问题，护甲操作不改血量或阵地控制。尚未迁移的旧数值输入仍明确标注不进入基础报文。
- **启动与手测**　两个PowerShell依次运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3` 与 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页“基地血量与护甲通知”选蓝方，未展开→展开；Qt独立栏和历史应出现“蓝方基地护甲展开”，重复展开不增加历史。蓝103选择红基地。换局清空，恢复Broker后可重试。[完整启动/停止与六步手测](../../simulator/scripts/README.md#手测对方基地护甲展开通知t-025)
- **L1 独立契约/状态**　正常Release构建、工作区13/13项CTest、`scripts/check-basic-data.ps1 -Configuration Release -SkipBuild`通过；另运行`tests/check_basic_data.py --client-check build/local-release/bin/RM27_ProtocolCheck.exe`核对两份手写字节和七份错误字节。覆盖存在性、未知扩展字段、错误线型、截断、独立最近值、历史挤出、静默、身份和局次清理。[构建](../../logs/t025-base-armor/build.log) · [CTest](../../logs/t025-base-armor/ctest.log) · [基础检查](../../logs/t025-base-armor/basic-check.log) · [独立字节](../../logs/t025-base-armor/independent-wire.log)
- **L2 模拟器/服务**　`python -X utf8 -m simulator.tools.check_outpost_events`19/19通过，实际AMQTT核对`080d`、非保留QoS0、断线/待同步/队列拒绝后重试及己方不发。综合`python -m simulator.tools.smoke_test`通过HTTP、Socket.IO、MQTT、UDP、错误视频反馈和停止回收。[事件专项](../../logs/t025-base-armor-simulator.log) · [综合冒烟](../../logs/t025-base-armor/smoke.log)
- **正常启动与资源**　实际运行`start.ps1 -CurrentRobotId 3`、`check.ps1 -Runtime`、`stop.ps1`均返回0；默认3333握手、8000健康及红3身份通过。只处理本轮资源，原先停止的Broker恢复停止，进程已退出、两端口无监听。[启动](../../logs/t025-base-armor/manual-start.log) · [运行检查](../../logs/t025-base-armor/manual-check.log) · [停止](../../logs/t025-base-armor/manual-stop.log) · [清理结果](../../logs/t025-base-armor/manual-resources-after.json)
- **L3 真实网页与Qt**　`tests/check_base_armor.py --configuration Release`最终网页版本通过。红3、蓝103共六次连接精确订阅QoS1；混合18条模拟事件全部非保留QoS0，两次受控本地发布拒绝均未发包、重试成功，两席业务发布为零。覆盖颜色、独立基地阵地栏、五条混排/淘汰、坏包恢复、静默、换局旧请求、身份不符、重连与停止重开。窗口截图目视确认文字清晰无重叠；测试服务和窗口均退出。[双席汇总](../../logs/check-base-armor-20261206-100035-730219/summary.json) · [抓包](../../logs/check-base-armor-20261206-100035-730219/broker.json) · [Qt实际截图](../../logs/t025-base-armor-visual/armor-notice.png)
- **检查中修复**　单侧新增测试曾错误假设默认shield=0及共用Mock回执，窗口脚本曾错误假设状态不带标题前缀、空摘要仍在可访问树；修正测试后复验通过，失败日志保留，未冒称产品错误。协议复核发现并修复护甲按钮夹带无关字段，随后完整双席再验。Git待提交版本只提取本轮净差异，原有26项修改保留。
- **待提交版本复核**　将本轮净差异放入独立检出目录，确认20个实现/检查文件与暂存内容一致。首次全量构建遇到MinGW启动`as.exe`失败，核对程序存在且可执行后降低到4路并行，重新构建成功；无源码规避。独立版本CTest12/12、基础编解码及模拟器19项、真实网页→Qt双席均通过（仍为18条模拟事件、2次本地拒绝、6次连接、零业务发布）。工作区13项和提交版12项的差异来自原有未提交CommonCommand检查；20个已跟踪文件的原有差异逐行核对不变，6个原有未跟踪文件未纳入提交。[首次构建失败](../../logs/t025-base-armor/delivery-build.log) · [重建](../../logs/t025-base-armor/delivery-build-retry.log) · [CTest](../../logs/t025-base-armor/delivery-ctest.log) · [基础检查](../../logs/t025-base-armor/delivery-basic.log) · [模拟器](../../logs/t025-base-armor/delivery-simulator.log) · [双席Qt](../../logs/t025-base-armor/delivery-qt/summary.json) · [源码一致性](../../logs/t025-base-armor/delivery-source-match.json) · [原有改动与链接核对](../../logs/t025-base-armor/preservation-and-links.json)
- **问题与剩余**　无新增P编号；P-007官方席位分发和真实基地动作仍未验证，P-009按最高QoS1执行。P-001/002/003/006不扩展。REQ-025尚余9/10/11/16四类、通用去重和现场验证，本次不宣称完整赛事实现。更新03/07/08/09/12/13、协议契约和手测说明；02/07/08历史审计状态不改。下一步为本页顶部事件16。

### 2026-12-05 T-025 重装进入强制退出缓冲通知

- **目标与依赖**　S6 / REQ-025 / T-025 / AT-025。复用 Event 订阅、T-015 的身份核验与局次/会话清理、已有五条历史；不依赖未完成的 T-046/047 时间和控制动作。接入事件 14 后共 11/16 类事件，需求整体仍部分完成。P-001/002/003/006 的既有改动不扩展到本切片。
- **依据与修正**　固定通信 PDF48 表2-1、PDF58–59 §2.2.7：服务器触发下发，最高 QoS1，字段1为 optional int32 编号，字段2为 optional string 参数。事件14未定义参数值，本轮仅接收省略/空串，保留存在性，非空不猜测。规则 PDF89 §5.4.3 已规定15秒撤离，通信 PDF70 §2.2.22另有 `remain_time_step`；纠正原“下一小步”可能暗示时长未定义的表述。本通知不从收包时间计时、不推断颜色或改变存活/控制/视频。四份PDF未修改。[原文与指纹核对](../../logs/t025-heavy-buffer/source-audit.txt)
- **实际改动**　客户端增加独立“最近一次进入强制退出缓冲期”和本局历史；事件15结果8仍单独保留到期。网页加入无参数表单，沿用忙碌、局次校验和失败反馈，移除旧“对方请求四级装配”按钮。另移除旧科技核心 `enemy_core_status=1` 自动误发14的联动，该值实际表示对方正在非四级装配。错误参数、错误线型、混合线型或截断包不覆盖有效通知。
- **启动与预期**　项目根目录两个PowerShell依次运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3` 和 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页触发进入缓冲，再发送装配结果“缓冲期到期，装配流程强制结束”。Qt应显示两条独立通知，历史旧到新，换局后清空。[完整手测、蓝方配置和正常停止](../../simulator/scripts/README.md#手测重装进入强制退出缓冲通知t-025)
- **L1 独立字节与状态**　正常Release构建通过；`scripts/check-basic-data.ps1 -Configuration Release -SkipBuild`通过。新增省略/空串两份固定字节和七份错误字节，覆盖存在性、未知扩展字段和错误类型；状态检查覆盖进入/到期独立、先到期后进入、历史挤出后独立保留、静默、身份/换局/重连/停止清理。工作区CTest 13/13通过；之后仅调整错误提示为“未定义参数值”并重建。[构建](../../logs/t025-heavy-buffer/workspace-rebuild.log) · [基础检查](../../logs/t025-heavy-buffer/basic-check.log) · [CTest](../../logs/t025-heavy-buffer/workspace-ctest.log)
- **L2 模拟器与正常启动**　`python -m simulator.tools.check_outpost_events`通过18/18；独立Broker核对省略/空参数均发 `080e`，11组非法参数和4组局次错误不发包，旧科技核心入口不再产生14；离线、局状态未同步、队列拒绝和重试均有检查。综合冒烟及正常红3 `start.ps1`→`check.ps1 -Runtime`→`stop.ps1`通过，8000/3333端口可再次绑定，本轮进程已退出，原先停止的Docker Broker恢复停止。[事件专项](../../logs/t025-heavy-buffer/simulator-final.log) · [冒烟](../../logs/t025-heavy-buffer/simulator-smoke.log) · [资源回收](../../logs/t025-heavy-buffer/manual-cleanup.json)
- **L3 真实网页与Qt**　`tests/check_outpost_stopped.py --configuration Release --browser`通过。红3、蓝103分别核对88、85次窗口状态，各从网页发送3条进入通知；独立抓包均为 `080e`，事件15结果8为 `080f120138`。坏包保留、空串恢复、历史容量、同局静默、换局、重连、身份不符和停止均通过，四次连接按QoS1订阅，两席业务发布为0。网页截屏已目视核对。[窗口与报文汇总](../../logs/check-outpost-stopped-20261205-205541-146914/summary.json) · [网页](../../logs/check-outpost-stopped-20261205-205541-146914/3/web-buffer-1.png)
- **复核修复**　独立审查发现自动检查的非浏览器分支把省略参数传成JSON null，已改为省略该键，随后实际执行默认入口并通过。同一审查还发现错误提示调整后测试仍断言旧文案，已同步并复验。补齐正常窗口检查器对新增两项控件的读取；原先26项工作区改动逐文件保存基线，交付复核只提取本轮净差异。[服务调用路径复验](../../logs/t025-heavy-buffer/workspace-service-path.log)
- **提交版复核与Git范围**　从主线单独提取20个源码/检查/手测文件的本轮净差异，独立Release构建、CTest 12/12、基础协议检查、红蓝真实网页与Qt联测均通过，仍为88/85次窗口观察、四次连接、零业务发布；实际模拟事件共94条，全部非保留QoS0。与工作区13项CTest的差异来自原有CommonCommand检查。暂存源码与实测副本逐字节一致，26项原有改动完整保留。本轮另把更新的六份planning文件纳入Git（此前被`/docs/`忽略），不改写历史审计结论。[独立构建](../../logs/t025-heavy-buffer/delivery-rebuild.log) · [独立CTest](../../logs/t025-heavy-buffer/delivery-ctest.log) · [独立字节](../../logs/t025-heavy-buffer/delivery-basic.log) · [独立网页与Qt](../../logs/t025-heavy-buffer/delivery-report.json) · [原有改动保留核对](../../logs/t025-heavy-buffer/preservation-check.json)
- **L4、问题与规划**　官方裁判设备、获准席位分发、真实机器人及15秒撤离动作未验证；继续按[P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)及P-009执行，未新增P编号。非空参数仍不解释。REQ-025剩余9/10/11/13/16五类、通用重复处理及现场验证未完成。本轮更新03/07/08/09/12/13、协议契约与手测说明，02/07/08历史审计表保留。下一步为本页顶部事件13，本轮不实施。

### 2026-12-04 T-025 步兵装配结果通知

- **交付与依据**　S6 / REQ-025 / T-025 / AT-025。旧网页只有两个装配快捷值及自由输入，旧 Qt 将事件 15 归入尚未展示。现在网页可选全部九种结果并带本局校验发送，步兵最近值与五条历史按有效通知更新。复用 T-015 的订阅、身份核验和局次清理。固定通信 PDF 第 48 页表 2-1、第 58–59 页 §2.2.7 规定服务器触发下发、最高 QoS 1、可选 int32 编号和可选字符串参数。规则 PDF 第 29 页 §3.3.1 限于本方可获取的赛事信息。九种结果与示例见[协议契约](../../libs/protocol/CONTRACT.md#event-比赛通知2026-12-04)和[原文截图](../../logs/t025-assembly-result/protocol-58.png)。
- **启动与预期**　项目根目录两个 PowerShell 分别运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`、`.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。等 ID 3 订阅就绪，在“全局事件通知”选择“装配结果通知”，分别触发“成功”和“超时”。最近一次应为超时，历史按成功、超时排列。换局后两处清空。[完整手测与正常停止](../../simulator/scripts/README.md#手测步兵装配结果通知t-025)
- **L1 字节与状态**　通过正常脚本完成 Release 构建。运行 `.\scripts\check-basic-data.ps1 -Configuration Release -SkipBuild`，独立的九份有效字节与七份异常字节全部得到预期结果；C++ 单测还检查错误线型、截断和混排后最近值的保留。工作区 CTest 13/13；从上轮主线单独提取本轮修改构建的交付版 CTest 12/12。数量差来自工作区已有的 CommonCommand 测试。[工作区基础检查](../../logs/t025-assembly-result/basic-release-final.log) · [工作区 CTest](../../logs/t025-assembly-result/workspace-ctest.log) · [交付版构建](../../logs/t025-assembly-result/delivery-build.log) · [交付版 CTest](../../logs/t025-assembly-result/delivery-ctest.log) · [交付版独立字节](../../logs/t025-assembly-result/delivery-wire.log)
- **L2 模拟器与启动**　`python -m simulator.tools.check_outpost_events` 17/17。独立订阅者逐条收到九种编码；11 组非法参数和 2 组局次错误未发包，最近成功提交的结果 8 仍保留。本地发布队列拒绝时返回错误。综合冒烟通过。另实跑默认红 3 启动、运行时检查和停止，网页 8000、MQTT 3333 均可再次绑定，项目原来停止的 Docker Broker 已恢复停止状态。[事件检查](../../logs/t025-assembly-result/simulator-final.log) · [模拟器冒烟](../../logs/t025-assembly-result/simulator-smoke.log) · [默认启停](../../logs/t025-assembly-result/manual-launch.log)
- **L3 真实网页、Broker 与 Qt**　`tests/check_outpost_stopped.py --configuration Release --browser` 在红 3、蓝 103 分别核对 79、76 次窗口状态，两席各从真实网页成功提交 11 条装配结果，每席均含全部九种。缺参、越界和重复参数中混入错误类型时，最近值和历史均保留，下一条有效通知清除坏包提示。混排、换局、重连、身份不符与停止清理均通过。四次连接以 QoS 1 订阅，86 条模拟器事件均为非保留 QoS 0，两席业务发布均为零。独立交付版复验得到相同计数。[两席逐项对照](../../logs/check-outpost-stopped-20261204-222719-051846/assembly-cross-check.json) · [交付版窗口与抓包汇总](../../logs/t025-assembly-result/delivery-qt/summary.json)
- **修复与复验**　发现合法字符串后附带同字段错误整数类型时，Protobuf 会将该整数保留为未知字段。现校验该字段的线型，并继续接受与 `param` 无关的扩展字段。首轮基础检查误用了修复前的检查器；并行联测时 Windows 也曾锁住可执行文件。关闭测试窗口后重新链接检查器和主程序，重跑上述独立字节、CTest 和两个席位的最终版本，均通过。[首次检查](../../logs/t025-assembly-result/basic-release-first.log) · [混合字段拒绝诊断](../../logs/t025-assembly-result/checked-param-wire-type.log) · [最终重建](../../logs/t025-assembly-result/workspace-rebuild.log)
- **L4 与下一步**　官方裁判设备、实际获准席位及机器人实机未验证，需现场对照同局裁判记录。涉及 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 和 [P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos)。本轮未涉及 P-001/002/003，无新增协议疑问。03、07、08、09、12、13 已更新。其余 6 类、通用去重及完整装配交互仍有各自的验收任务；下一项为本页顶部的事件 14。

- **Git 与收尾**　本轮 20 个文件已提交，手测指南随代码分发。本地与 GitHub `main` 均为 `998ba9f`，提交树和独立验收版一致。按原仓库忽略规则，规划与详细日志保存在本机。逐文件核对，本轮开始前的 26 项修改按原内容保留。测试窗口、临时服务和交付检查工作树已回收。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/998ba9f12c8d4cf32475ee503bb8a0e2eea32fec) · [交付与远端核对](../../logs/t025-assembly-result/git.json) · [既有修改对照](../../logs/t025-assembly-result/isolation.json)

### 2026-12-04 T-025 步兵比赛淘汰通知

- **依据与范围**　S6 / REQ-025 / T-025 / AT-025，仅接入事件 1。通信第 48、58–59、80 页给出触发式下行、最高 QoS 1、可选 int32 编号与可选 string 参数及机器人编号表。该事件的两个身份依次为被淘汰方、淘汰方。没有固定长度、时间单位或单独局号。比赛规则第 29 页 §3.3.1 将本方可获知的比赛关键事件纳入可接收信息。沿用 T-015 的订阅、席位身份与局次清理。[协议样本与依据](03_Protocol_Coverage.md#07-event) · [原文](../../logs/t025-elimination/protocol-58.png)
- **源码核对与修复**　原通用网页可手填事件 1，Qt 对此编号只给出尚未展示的诊断。旧模拟器三处在直接改血量、调整血量或判罚后将 0 填入未知身份；在旧队列中还出现过两个位置写反。现在这些路径保留原血量、复活处理。有两个明确身份的比赛演示按当局实际发布，网页同样通过受局次保护的发布入口。解析复用附录二身份，与 `RobotStaticStatus.robot_type` 无关。Qt 单独显示最近一次淘汰，并将通知放入本局最近五条。
- **手动复现**　在根目录分别运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3` 和 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页选择“比赛淘汰通知”，先填被淘汰方红 1、淘汰方蓝 101，Qt 最近值和历史均应显示“蓝方重装（101）淘汰红方重装（1）”；交换编号后两方随之交换。清空任何一栏应提示补选，换局后应显示“未收到”。[手测、蓝席与停止步骤](../../simulator/scripts/README.md#手测步兵比赛淘汰通知t-025)
- **L1 独立契约与状态**　通过正常脚本构建 Debug、Release。工作区两版 CTest 各 13/13 通过。按固定 PDF 手写示例、反序、单编号、保留号和省略参数报文，实际 C++ 解码器分别接受 2 份、拒绝 3 份；编解码及会话测试还核对原文、边界和历史清理。[独立报文](../../logs/t025-elimination/independent-wire.json) · [Debug](../../logs/t025-elimination/client-debug-ctest.log) · [Release](../../logs/t025-elimination/release-ctest.log)
- **L2 模拟器与启停**　运行 `python -m simulator.tools.check_outpost_events`，17/17 通过，包括独立 MQTT 抓包、输入缺项/编号错误、旧局拒绝、演示按局次发布及血量归零不生成虚构淘汰。原有综合冒烟通过。另用临时本机 Broker 实跑默认启动、健康检查和停止，确认网页提供两个选择框，结束时 3333、8000 端口均可重新绑定。[模拟器专项](../../logs/t025-elimination/simulator-events.log) · [综合冒烟](../../logs/t025-elimination/simulator-smoke.log) · [正常启停](../../logs/t025-elimination/manual-launch.log)
- **L3 真实网页至 Qt**　运行 `tests/check_outpost_stopped.py --configuration Release --browser`。红 3、蓝 103 分别核对 65、62 次窗口状态。两种淘汰报文各由网页实际提交 4 次，四次网页缺项均为零发包。直接投递单编号时显示坏包，下一条有效通知清除提示。五条混合历史、独立最近值、换局、重连、身份不符和停止均通过。两席四次连接均以 QoS 1 订阅；混合回归共 64 条模拟器赛事通知，均为非保留 QoS 0，步兵业务发布为零。[逐席核对](../../logs/check-outpost-stopped-20261204-220020-684355/elimination-cross-check.json) · [网页漏选截图](../../logs/check-outpost-stopped-20261204-220020-684355/3/web-elimination-1-1-.png)
- **独立交付版**　从上一版主线单独提取本轮程序和手测指南，重新构建 Release。交付版 CTest 12/12、模拟器 17/17、红蓝 Qt 完整联测均通过。工作区另有一个原先未提交的 CommonCommand 检查，因此两处 CTest 总数不同。第一次预构建命令引用了不存在的测试目标，随后改用项目原有完整构建入口通过。[独立构建](../../logs/t025-elimination/delivery-build.log) · [CTest](../../logs/t025-elimination/delivery-ctest.log) · [模拟器](../../logs/t025-elimination/delivery-simulator.log) · [双席 Qt](../../logs/t025-elimination/delivery-qt/summary.json)
- **L4 与剩余范围**　官方裁判设备、获准席位分发及机器人现场未验证，需现场对照同局裁判记录。涉及 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 的席位边界与 [P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos) 的 QoS 复核。P-001/002/003 的特殊约定本轮未涉及，无新增协议疑问。已更新 03、07、08、09、12、13；需求仍为 7 项已完成、36 项部分完成、37 项未实现。余下七类事件、通用重复报文处理及现场验收分开跟踪。下一项是事件 15 的只读装配结果。

- **Git 与收尾**　本轮 22 个跟踪文件已提交。本地和 GitHub 的 `main` 均为 `f38ccec`。提交树与独立验收版本相同，原有 20 个已修改文件及 6 个未跟踪文件的工作保留。规划和运行日志按仓库忽略规则留在本机，手测指南与代码已推送。已回收测试窗口、临时服务与独立工作树。[提交](https://github.com/zwz-2021/RM27_Client/commit/f38ccecbca1400508277229732f59a6f6c265259) · [远端与工作区核对](../../logs/t025-elimination/git.json)

### 2026-12-04 T-025 大机关成绩首次提交失败后改分重试

- **范围与依据**　S6 / REQ-025 / T-025 / AT-025。沿用事件 3、4 的编解码和 T-015 的身份、连接及换局清理。固定通信 PDF 第 48 页表 2-1、第 58–59 页 §2.2.7 规定服务器触发下发 `Event`，最高 QoS 1，第 1 字段为可选 int32 编号，第 2 字段为可选字符串。成绩按灯臂数、平均环数排列，英文逗号分隔；激活类型 `2` 表示大机关。本条未规定固定包长或两份通知的发送顺序。规则 PDF 第 29、99–100 页给出本方信息和成绩范围。重试和回执属于本地模拟器操作。
- **核对与改动**　上轮进度与源码相符：第一次发布被拒时服务端尚未锁定成绩，但网页只显示通用 MQTT 错误，既有 Qt 联测只在第二次发布时注入故障。本轮由模拟器返回成绩、激活通知各自的提交情况，允许保留输入并改分。手测入口可选择故障位置；自动检查核对两个输入框、机关状态、工作台历史和两栏最近值。Qt、网页、协议继续使用原有正常入口。
- **手动复现**　在根目录运行 `.\simulator\.venv\Scripts\python.exe tests/manual_rune_retry.py --fail-at score`。打开打印的网页，在另一个 PowerShell 运行打印的 Release 客户端命令。红 3 订阅就绪后选红方大机关，开始后填 8 臂、8.5 环并点完成。网页应显示两项均未发送并保留输入；改为 10 臂、9.6 环直接点完成，Qt 应依次新增成绩、激活，重按无新增。先关闭客户端，再在手测终端回车。[完整步骤](../../simulator/scripts/README.md#手测大机关成绩首次提交失败后改分重试t-025)
- **L1 独立字节与状态**　运行 `.\scripts\build.ps1 -Configuration Release`。实际编译成功，`protocol_basic`、`basic_session` 两项 CTest 通过。手写原成绩、拒绝样本、协议示例新成绩及大机关激活的四份报文，C++ 解码结果逐项一致。独立状态检查另验证已有草稿在首次提交失败后可继续编辑。[构建](../../logs/t025-first-score-retry/build.log) · [CTest](../../logs/t025-first-score-retry/ctest.log) · [独立字节](../../logs/t025-first-score-retry/independent-wire.json)
- **L2 模拟器与复现入口**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_outpost_events` 通过 14 项，涵盖真实 Socket.IO、临时 Broker 和首次本地发布拒绝。两种手测模式均实跑到退出，网页和 MQTT 端口释放、临时配置删除。[模拟器完整日志](../../logs/t025-first-score-retry/simulator-final.log) · [首条拒绝手测](../../logs/t025-first-score-retry/manual-score/manual-smoke.json) · [第二条拒绝回归](../../logs/t025-first-score-retry/manual-default/manual-smoke.json)
- **L3 网页、Broker 与 Qt**　`.\simulator\.venv\Scripts\python.exe tests/check_rune_retry.py --configuration Release`。红 3 和蓝 103 各 13 步。先有 7 臂、8.25 环，拒绝新填的 8 臂、8.5 环后，输入框仍显示新草稿，Qt 历史和最近值仍显示原成绩。更正为 10 臂、9.6 环后，Broker 把成绩和激活各送一条，再按完成两端零新增。整套回归含先成功一半、同分新一次及换局，合计 6 次故障注入、18 条事件，步兵业务发布为零。首次启动自动联测时 Node 未找到已有的 Playwright 库；将随环境提供的模块目录加入当前终端 `NODE_PATH` 后重新运行，最终文案也在两个真实窗口复验通过。[环境问题日志](../../logs/check-rune-retry-20261204-213356-084351/3/browser-driver.log) · [逐步结果](../../logs/check-rune-retry-20261204-213617-311598/summary.json) · [网页失败截图](../../logs/check-rune-retry-20261204-213617-311598/3/web-rune-2-score-refused.png) · [抓包和退出核对](../../logs/t025-first-score-retry/workspace-audit.json)
- **L4 与规划**　[P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 对应正式席位授权，[P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos) 补记本轮实抓。官方裁判设备和机器人实机未验证，需在获准席位对照当局裁判记录。P-001、P-002、P-003 均未涉及，无新增协议疑问。07、08、09、12 和本页更新，历史审计保留，需求统计仍为 7 项完成、36 项部分完成、37 项未实现。下一小步是赛事淘汰通知（事件 1）。

- **普通入口与独立交付版**　额外运行 `tests/check_outpost_event.py --configuration Release --browser`，未注入提交故障的普通网页完成、小机关、坏输入、换局和重连检查通过。普通回归日志中 Windows 关闭连接的回调记录过一次 10054，脚本正常退出，三次连接的订阅与本轮通知断言均通过。[普通回归](../../logs/check-outpost-event-20261204-213903-517818/summary.json) · [运行日志](../../logs/t025-first-score-retry/normal.log)。从上轮主线另建工作树，只应用本轮六文件的差异。重新构建 Release 客户端及协议、会话检查器成功，CTest 2/2、模拟器 14/14、红蓝两席各 13 步均通过。[独立构建](../../logs/t025-first-score-retry/delivery-build.log) · [CTest](../../logs/t025-first-score-retry/delivery-ctest.log) · [模拟器](../../logs/t025-first-score-retry/delivery-simulator.log) · [交付版 Qt](../../logs/t025-first-score-retry/delivery-qt/summary.json)
- **Git 与资源**　本地 `main` 和 GitHub `main` 经独立查询均为 `5f95af5`。本轮六文件、手测指南及自动复验随提交分发。原工作区的 26 项逐文件比较一致，临时工作树及测试窗口均已回收。规划和运行证据按仓库忽略规则保存在本机。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/5f95af54b57e6260bdee21cf19b4dd2a2fc99a63) · [差异核对](../../logs/t025-first-score-retry/isolation.json) · [远端与工作区核对](../../logs/t025-first-score-retry/git.json)

### 2026-12-04 从 RM26 客户端复核 P-007 四项开发依据

- 按 T-074 更新 [P-007 四项开发依据与现场验证](09_Open_Questions.md#p-007-四项开发依据与现场验证)。从 RM26 正常窗口分别追踪视频接收、机器人状态、界面操作、网络发布、服务器同步和本地身份切换。对照固定 RM27 比赛规则第 14、22、29、62、109–112、130 页、通信第 34–35、47–51、60–75 页和制作规范第 36、47 页。
- 复核结果包括官方主图传与旧英雄私有相机的区别、普通小地图确有哨兵路径、地图先画点后尝试发送、旧端只订阅哨兵结果而缺少界面处理，以及飞镖面板确实用下行目标和闸门状态回填。同时查看旧项目的赛场截图和录屏说明，截图可辨认局时、血量、哨兵标点与事件，辅助相机在该段未开启。
- 本轮为资料与源码核查，无需启动程序。可从 P-007 的四行对照打开各条源文件并复核所列行号。已核对引用路径和新旧章节入口。现有开发范围没有必须由队伍追加的决定。RM27 官方图源、各席数据分发、请求的现场回报和多席并机仍未验证，程序实现和验收进度按原任务记录。

### 2026-12-04 细化 P-007 需要队伍补充的场景

- 按 T-074 重写 [P-007 当前问题](09_Open_Questions.md#p-007-可以直接回答的四个场景)。分别问指挥席队伍终端收到哪路视频、没有空中和飞镖时能看到哪些哨兵状态、队伍终端发的请求在哪一端得到结果，以及多个席位同时使用或赛前更换配置后的实际表现。每项列出已知依据、缺的观察及对界面的影响。
- 对照固定通信 PDF 第 34–35、47、51、64、66–68、73–75 页、比赛规则第 22、29、62、109–111、130 页及制作规范第 36、47 页，核对席位分工、接入与键鼠来源、视频分片头、哨兵坐标归属及三类交互的收发方向。复核时可直接打开上述四个场景，按一项补充队内约定或观察。本次为文档核对，无需启动程序。
- 红 6、蓝 106 及既定席位分工继续作为开发依据。本次未取得新的 RM27 官方配置或设备记录，实际授权和现场收发仍为未验证。

### 2026-12-04 RM26 云台手与 RM27 指挥手职责对照

- 按[赛季研究中的本地资料清单](14_Season_Client_Study.md#资料与证据范围)对照 RM26 比赛规则 V2.2.0 和 RM27 比赛规则 V1.0.0。复核时可先看两季表 3-2，再看空中、哨兵、飞镖条款。下列页码均从 PDF 封面算第 1 页。本次为文档核对，无需启动客户端或模拟器。
- **空中职责有变。** RM26 云台手管空中云台、呼叫或暂停空中支援，另由有资格的飞手负责机体起降等操作（26 规则第 24、113、139、141 页）。RM27 取消旧空中支援机制。指挥手可操作机库，飞行器全自动运行，安全员观察飞行并在紧急情况下停桨（27 规则第 14、22、28、130 页）。
- **地图、哨兵和飞镖都有前身。** 两季该席都有大地图，可在准备阶段选择哨兵自动或半自动，赛中转发标记、处理补给与复活、切换姿态。即使空中与飞镖均未上场，两季也都允许该席使用对应的官方选手端（26 规则第 24、115、118 页，27 规则第 22、109–110、112 页）。两季均由该席决定飞镖开闸时机并控制发射。RM26 在对方前哨站被击毁后可选择基地目标，RM27 开闸前可选前哨站或基地目标，选前哨站并命中后，同次开闸期间可改选一次基地目标（26 规则第 116–117 页，27 规则第 111 页）。
- **涉及 [P-007](09_Open_Questions.md#2026-12-03-用户说明指挥手沿用云台手身份)。** 两季通信协议 §1.3.1 均描述大地图可向指定己方机器人或全体发标记，RM27 此处仍写“云台手”（26 通信第 33 页，27 通信第 34–35 页）。本项目按已定的红 6、蓝 106 开发指挥席接入。RM27 自定义终端的实际图源和逐项收发权限仍待官方现场验证。

### 2026-12-04 T-025 大机关成绩已提交时的网页重试

- **本轮范围**　S6 / REQ-025 / T-025 / AT-025。沿用 T-015 的身份和换局清理、事件 3/4 的收发和工作台历史。上轮实际只在模拟器单侧测过第二次提交失败，正常完成走过真实 Qt。本轮要求网页能报告实际提交结果，原成绩可续发，步兵历史能保留两次独立取得的相同成绩。
- **依据**　固定通信 PDF p48 表 2-1、p58–59 §2.2.7 定义服务器触发下发 `Event`，最高 QoS 1。字段 1 是可选 int32 编号，字段 2 是可选字符串。事件 3 参数依次为灯臂数、平均环数，用英文逗号分隔；事件 4 参数 `2` 表示大机关。规则 p29 §3.3.1、p99–100 §5.6.3 表 5-22、5-23 对应己方信息和成绩范围。消息没有序号、固定包长或两条通知的强制顺序。按原成绩补发是模拟器的本地行为。已核对四份固定 PDF，协议映射沿用既有定义。
- **实际改动**　服务器保存已提交的原成绩，阻止覆盖它的失焦草稿和改值重试。网页按这次实际提交的编号回执，原值续发显示“已按原成绩补发事件 4”。被拒的输入留在表单供核对，较早的草稿回执与当前提交分开处理。完成请求处理中禁用开始与重置按钮。Qt 沿用现有会话和显示。本轮故障只在测试进程的本地 MQTT 提交处产生。
- **启动与预期**　在根目录运行 `.\simulator\.venv\Scripts\python.exe tests/manual_rune_retry.py`，打开打印的网页，在第二个 PowerShell 执行打印的 Release 客户端命令。红 3 输入 7 臂、8.25 环并完成，工作台先只有成绩。改成 8.5 环应被拒，改回 8.25 环只补激活。新一次同分应另有成绩和激活两行。用 `r` 再设置一次失败后换局，旧重试失效。关闭 Qt，手测终端直接回车。[手测与常规启停](../../simulator/scripts/README.md#手测大机关成绩已发送时补发激活通知t-025)
- **L1 独立字节和状态**　Release 构建通过。三份手写字节由 C++ 解码为协议例子 `10,9.6`、本轮成绩 `7,8.25` 和大机关激活。CTest 的 `protocol_basic`、`basic_session` 均通过。`.\scripts\check-basic-data.ps1 -Configuration Release -SkipBuild` 的跨语言检查和 13 项模拟器基础检查通过。[独立报文](../../logs/t025-rune-retry/independent-wire.json) · [构建](../../logs/t025-rune-retry/build.log) · [CTest](../../logs/t025-rune-retry/ctest.log) · [跨语言与基础检查](../../logs/t025-rune-retry/contracts.log)
- **L2 模拟器与手测入口**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_outpost_events` 通过 13/13，包含真实临时 Broker、成绩锁定与换局。Edge 表单另验非法草稿的失焦反馈、保留输入、小数精度和正常完成。手测入口实跑失败、改值、原值续发、同分新一次及再次设置故障；退出后网页和 MQTT 端口均已释放，临时配置已删除。[服务侧](../../logs/t025-rune-retry/simulator-events.log) · [网页](../../logs/t025-rune-retry/browser-form-final.log) · [手测入口和资源回收](../../logs/t025-rune-retry/manual-smoke.json)
- **L3 真实 Qt 闭环**　`.\simulator\.venv\Scripts\python.exe tests/check_rune_retry.py --configuration Release` 通过。红 3、蓝 103 各十步的事件发包数均为：部分成功 1、改值失焦 0、改值完成 0、原值续发 1、重复完成 0、同分新一次 2、再次部分成功 1、换局 0、旧重试 0、新局完成 2。两席共 14 条事件，4 次测试注入拒绝，步兵业务发布 0。逐步核对网页、报文、历史与两项独立最近值，两个窗口均正常退出。[工作区结果](../../logs/check-rune-retry-20261204-200652-396638/summary.json) · [交付版红席](../../logs/t025-rune-retry/delivery-qt/3/steps.json) · [交付版蓝席](../../logs/t025-rune-retry/delivery-qt/103/steps.json)
- **失败与交付复验**　首跑的测试用 MQTT 回执缺少消息编号；修正后，证据采集又假定“未收到”的摘要一定有窗口控件。已保留状态和完整历史断言，按实际窗口保存空摘要，两席从头通过。[首次失败](../../logs/check-rune-retry-20261204-200300-333926/summary.json) · [第二次失败](../../logs/check-rune-retry-20261204-200536-984953/summary.json)。另从上轮主线独立检出，仅叠加本轮差异。首次调用构建时写错检查目标名，核对后使用 `RM27_SessionCheck`。独立树 Release 客户端、编解码及会话检查构建成功，两项 CTest、13 项模拟器检查、真实红蓝步兵闭环均通过。[独立构建](../../logs/t025-rune-retry/delivery-build.log) · [CTest](../../logs/t025-rune-retry/delivery-ctest.log) · [模拟器](../../logs/t025-rune-retry/delivery-simulator.log) · [双席复验](../../logs/t025-rune-retry/delivery-qt/summary.json)
- **L4 与规划**　官方裁判设备、获准席位及实机未验证，待现场逐条对照当局裁判记录。涉及 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 和 [P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos)，没有新增问题；P-001 至 P-003 本轮未涉及。07 细分失败位置，08 增加验收场景，09 补抓包，12 增加手测入口，13 维护状态及下一步。全表仍为 7 项完成、36 项部分完成、37 项未实现。

- **普通入口与交付**　交付版另运行 `tests/check_outpost_event.py --configuration Release --browser`，正常机关表单及其共用的通知、换局和工作台回归通过。[常规联测结果](../../logs/t025-rune-retry/normal-qt/summary.json)。本轮 11 个代码、测试及手测指南文件已提交，本地和 GitHub 的 `main` 均为 `729ff1c`。逐项核对原工作区 26 项改动，四个重叠文件仅提交本轮差异。临时验证工作树已回收；规划与证据按仓库忽略规则保存在本机。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/729ff1cb4fc02a22790edb63579590da08f172d3) · [工作区保留核对](../../logs/t025-rune-retry/isolation.json) · [本地和远端核对](../../logs/t025-rune-retry/git.json)

### 2026-12-04 T-025 大机关成绩加入本局历史

- **本轮范围**　S6 / REQ-025 / T-025 / AT-025。只读步兵席接收一份有效大机关成绩时，独立成绩栏更新，历史追加一条。机关大小另列一条。沿用 T-015 的身份、连接和局次清理，已有的网页完成操作、发布器和事件解析可直接支撑本轮。复核上一轮红蓝结果与源码后，确认当时成绩只在独立栏显示。
- **固定依据**　通信 PDF 阅读器第 48 页表 2-1、第 58–59 页 §2.2.7 定义服务器触发下发 `Event`，最高 QoS 1。字段 1 为可选 int32 编号，字段 2 为可选字符串。事件 3 的两项依次是成功灯臂数、平均环数，以半角逗号分隔；事件 4 的参数 1、2 分别是小、大机关。规则第 29 页 §3.3.1 限定己方可获取的赛事信息，第 99–100 页 §5.6.3 表 5-22、5-23 给出成功灯臂 5–10、平均环数 1–10 的范围。该通知无数组、序号、时间戳、规定的固定包长或两条之间的先后要求。历史按本地实收顺序保留五条。[四份原件的指纹与相关页](../../build/t025-result-history/sources.json)
- **实现与手测**　会话将已通过成绩校验的事件追加至现有五条队列。历史行与独立成绩栏共用原显示格式。网页、模拟器、协议定义和 Qt 页面已具备所需入口。项目根目录的两个 PowerShell 分别执行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`、`.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。在网页完成 7 臂、8.25 环的大机关，再完成小机关，历史应依次显示成绩、大机关已激活、小机关已激活。再发三条阵地通知可观察旧成绩移出，独立栏仍显示 7 / 8.25。[逐步选项、蓝席配置和停止方法](../../simulator/scripts/README.md#手测大能量机关成功激活结果t-025)
- **L1 独立字节与状态**　6 份手写合法报文与 Python 编解码及 Release C++ 解码一致，6 份坏成绩样本被拒绝。运行 `.\scripts\build.ps1 -Configuration Release`、Release 全部 CTest 和 `.\scripts\check-basic-data.ps1 -Configuration Release -SkipBuild`。工作区 13/13 项 CTest 及跨语言检查通过。会话检查覆盖原始参数及小数显示、顺序、小机关、旧成绩移出、过期身份和换局首条重填。[独立样本](../../build/t025-result-history/independent-wire.json) · [构建](../../logs/t025-score-history/build.log) · [CTest](../../logs/t025-score-history/ctest.log) · [跨语言检查](../../logs/t025-score-history/wire.log)
- **L2 模拟器单侧**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_outpost_events`，13/13 通过。实际临时 Broker 收到大机关两条非保留 QoS 0 事件和小机关的一条激活。故障注入覆盖第二条发布失败后的重试、错误输入与换局。此处的故障重试证据来自模拟器单侧。[模拟器专项日志](../../build/t025-result-history/simulator-events.log)
- **L3 真实 Qt 工作台**　运行 `.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser`，使用 Edge 和正常 Qt 启动入口。红 3、蓝 103 在各自网页完成 7 臂、8.25 环的大机关，Broker 依次转发成绩、激活，小机关各只发激活。实际窗口分别采集 58、55 次，核对了完整五行、旧成绩移出后的独立栏、错误成绩、静默、换局重填、身份错配、重连和停止。全套混合操作共发布 56 条非保留 QoS 0 事件，两席发出的业务消息均为零。两个窗口正常关闭。[双席验收](../../logs/check-outpost-stopped-20261204-185532-199804/summary.json) · [窗口摘录](../../logs/t025-score-history/workspace-qt.json) · [抓包](../../logs/check-outpost-stopped-20261204-185532-199804/broker.json)
- **正常启停与网页回归**　用临时端口运行红 3 的 `start.ps1`、`check.ps1 -Runtime`、`stop.ps1`，健康页确认 MQTT 已连、红 3 身份和事件清单，网页含机关控制区。结束时 HTTP、MQTT 端口均已释放。另跑 `.\simulator\.venv\Scripts\python.exe tests/check_outpost_event.py --configuration Release --browser`，首次在换局后同时匹配前哨血量和装甲两个空回执，修正测试定位到血量回执后全套通过。覆盖 12 次事件表单和大机关编辑、完成、重复点击、小机关完成、错误环数五种操作。本机两个网页专项使用 Node 可加载的 `playwright-core`。[正常启动和清理](../../logs/t025-score-history/launch.json) · [首轮失败位置](../../logs/check-outpost-event-20261204-185732-055782/summary.json) · [修正后完整复验](../../logs/check-outpost-event-20261204-190133-559971/summary.json)
- **L4 与问题记录**　官方裁判设备、获准的 RM27 步兵席和机器人实机未验证。取得现场条件后，逐条对照当局裁判记录及两席窗口。沿用 [P-007 席位授权](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)、[P-009 QoS](09_Open_Questions.md#p-009mqtt-消息的实际-qos)，本轮没有新增规则问题，P-001 至 P-003 不涉及。REQ-025 仍有八类事件、通用去重和现场验收。全表仍为 7 项完成、36 项部分完成、37 项未实现。
- **独立交付复验**　从开工主线单独检出，只叠加本轮六个文件。整棵源码树与实际提交相符。Release 从头构建，CTest 12/12 通过，红 3、蓝 103 的同一套真实网页至 Qt 检查再次通过，两个窗口正常退出。工作区额外一项 CTest 来自此前的 `CommonCommand` 改动。独立工作树已回收。[独立构建](../../logs/t025-score-history/delivery-build.log) · [独立 CTest](../../logs/t025-score-history/delivery-ctest.log) · [双席原始证据](../../logs/t025-score-history/delivery-qt/summary.json)
- **规划与 Git**　更新 03 的事件映射、07 的任务拆分、08 的验收条件、09 的 P-009 抓包、11 的会话与展示说明、12 的手测入口，以及本页的需求状态与下一小步。02、07、08 的历史审计状态保留。代码、回归检查和手测指南已提交并推送，独立查询确认本地及 GitHub 的 `main` 均为 `72d5bbc`。开工时的 26 项改动已逐文件核对保留。规划与日志依仓库忽略规则存放在本机。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/72d5bbc600c8723b1b3aa9d13f430dc180b6bb57) · [差异核对](../../logs/t025-score-history/isolation.json) · [本地和远端核对](../../logs/t025-score-history/git.json)

### 2026-12-04 T-025 能量机关已激活通知加入本局历史

- **可见目标和范围**　S6 / REQ-025 / T-025 / AT-025。工作台将事件 4 与基地、前哨通知依收到的先后混排，显示最近五条，独立的“最近一次能量机关激活”可以保留更早的记录。沿用 T-015 的匹配身份、会话和局次清理。上一轮 13 与代码、实测日志均已包含基地历史，07 的“下一段”仍写着基地。本轮已将该处与 13 对齐。
- **固定依据**　通信协议阅读器第 48 页表 2-1、第 58–59 页 §2.2.7 规定 `Event` 由服务器触发下发至自定义终端，最高 QoS 1。字段 1 为可选 int32 编号，字段 2 为可选字符串。编号 4 的字符 `1`、`2` 分别表示小、大能量机关已激活。该通知没有阵营、量纲、数组、事件序号、时间戳或规定的固定报文长度。规则第 29 页 §3.3.1 限定己方可获取的信息，第 98–102 页 §5.6.3 区分正在激活与已激活。五条容量为本地展示选择。[四份固定资料的指纹与条款](../../logs/t025-activation-history/sources.json)
- **实现**　会话接到有效激活通知时，同时更新最近激活栏和五条历史。两处共用机关大小文字。已接入的事件 3 仍单独保留成绩。本轮复用现有网页、发布器、订阅、编解码以及身份和局次清理。补充了 C++ 会话回归和红蓝席真实窗口检查，更新了工作台标题和手测指南。
- **手动复现**　在项目根目录分两个窗口执行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3` 和 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页按表发送小机关、红基地、大机关、蓝前哨阵地、红前哨被摧毁、蓝基地。第六次后列表从红基地开始，大机关排第二。切到新局后重发小机关，列表应只有一行。[逐步选项、蓝席与停止方法](../../simulator/scripts/README.md#手测能量机关加入本局通知历史t-025)
- **L1 独立字节与状态**　手写 `08 04 12 01 31`、`08 04 12 01 32` 与 Python 编解码、Release C++ 解码一致。C++ 拒绝缺少编号、缺参、空串、非法值、多位字符串、错误类型和截断共七个输入。工作区 Release 构建、CTest 13/13 和 `.\scripts\check-basic-data.ps1 -Configuration Release -SkipBuild` 通过，会话检查覆盖身份过期、不同通知混排、淘汰、局次缺失与明确换局。[字节对照](../../logs/t025-activation-history/activation-bytes.json) · [构建](../../logs/t025-activation-history/build.log) · [CTest](../../logs/t025-activation-history/ctest.log) · [跨语言](../../logs/t025-activation-history/wire.log)
- **L2 模拟器与服务**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_outpost_events`。首次在测试 Broker 退出时遇到 QoS 1 确认等待被取消。检查探针只需用首份局次报文确认就绪，改为此时结束对该周期主题的订阅并等待退订确认，再继续检查 Event。修复后连续两次通过 13/13，覆盖合法的两种激活、错误局次、非法参数和真实发布。红 3 的正常 `start.ps1`、`check.ps1 -Runtime`、`stop.ps1` 在临时端口运行通过，退出后 HTTP、MQTT 端口均已释放。[首轮记录](../../logs/t025-activation-history/simulator.log) · [两轮复验之一](../../logs/t025-activation-history/simulator-final-1.log) · [另一轮](../../logs/t025-activation-history/simulator-final-2.log) · [正常启停](../../logs/t025-activation-history/launch.json)
- **L3 正常 Qt 工作台**　运行 `.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser`。首轮红席六条正确，随后测试在重复打开 Edge 时等待网页连接超时。测试驱动改为每席复用一个网页、逐次确认席位与回执。重跑完整通过，两席共 54 次网页操作、46 条非保留 QoS 0 事件、99 次窗口观察。两席均验到第六条的五行、全部机关通知移出后独立栏仍为“大能量机关已激活”，以及新局首条“小能量机关已激活”。坏包、成绩单独到达、无事件期间、身份错配、重连、停止及零业务发布均有窗口或抓包证据。两个 Qt 窗口均正常退出。[首次中断](../../logs/check-outpost-stopped-20261204-133648-439577/summary.json) · [红蓝窗口逐行核对](../../logs/t025-activation-history/workspace-qt.json) · [专项结果](../../logs/check-outpost-stopped-20261204-134143-489238/summary.json) · [抓包](../../logs/check-outpost-stopped-20261204-134143-489238/broker.json)
- **L4 和剩余范围**　没有获准的 RM27 官方步兵席、当局裁判记录和机器人实机，现场接收范围、真实顺序及换局仍未验证。沿用 [P-007 席位授权](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)、[P-009 MQTT 等级](09_Open_Questions.md#p-009mqtt-消息的实际-qos)。没有新增协议问题，P-001 至 P-003 的专属名单与类型映射未涉及。REQ-025 整体仍为部分完成，全表 7 项完成、36 项部分完成、37 项未实现。
- **交付复验**　从开工时的 `e45f34f` 单独检出源码，只叠加本轮八个文件。独立 Release 全量构建、CTest 12/12、跨语言检查、模拟器 13/13 和原单次网页操作入口均通过。工作区多出的 CTest 来自开工前的 CommonCommand 改动。独立版本的同一双席网页专项再次通过，两席第六条后的五行与工作区逐字一致，分别取得 51、48 次窗口观察，正常退出。已核对这份源码树与提交树一致。[独立构建](../../logs/t025-activation-history/delivery-build.log) · [CTest](../../logs/t025-activation-history/delivery-ctest.log) · [跨语言](../../logs/t025-activation-history/delivery-wire.log) · [模拟器](../../logs/t025-activation-history/delivery-simulator.log) · [单次表单](../../logs/t025-activation-history/delivery-single-form.log) · [双席端到端](../../logs/t025-activation-history/delivery-qt/summary.json)
- **规划和 Git**　03 更新事件 4 到工作台的映射，07 修正任务衔接，08 增加验收场景，09 补记 P-009 抓包，11、12 和本页更新历史内容、手测、状态与下一小步。保留既有需求、阶段及历史审计状态。代码、检查和手测指南提交并推送至 `main`，本地与远端均为 `2ee9a50`。按仓库忽略规则，规划与实测证据保存在本机。已逐文件核对开工前 26 项改动仍在。[本轮提交](https://github.com/zwz-2021/RM27_Client/commit/2ee9a50bfbfe7e3953058aab3acd28fd0882aa98) · [交付文件核对](../../logs/t025-activation-history/isolation.json) · [原工作区保留核对](../../logs/t025-activation-history/preservation.json) · [远端核对](../../logs/t025-activation-history/git.json)

### 2026-12-04 T-025 基地阵地控制变化加入本局历史

- **本轮目标与依据**　S6 / REQ-025 / T-025 / AT-025。步兵席复用已接入的 `Event`、基地表单、可识别的静态身份和 T-015 的会话、局次清理。固定通信协议阅读器第 48 页表 2-1、第 58–59 页 §2.2.7 定义服务器向自定义终端触发下发，最高 QoS 1，字段 1 为可选 int32 编号，字段 2 为可选字符串。7、8 分别指红、蓝基地，字符 `1` 表示基地原属方完全控制，`2` 表示对方临时控制。此消息无数组、计量单位、固定报文长度、时间戳或序号。规则手册第 29 页 §3.3.1 给出己方可获取赛事信息的范围，第 97 页 §5.6.2 说明只有基地初始拥有方能完全控制。五条容量及收到的先后顺序由本地界面决定。[固定文档指纹及查阅页](../../logs/t025-base-history/sources.json)
- **实际改动**　会话对有效的基地和前哨阵地变化分别更新最近值，同时把同一份通知追加到五条列表。工作台历史和独立基地行共用阵地与控制方的解释。第六条只淘汰最早一条；明确换局、身份错配、重连或停止时清理。模拟器、网页、共享协议已有四种基地组合，直接复用现有入口。修改了会话状态检查、真实窗口读数和双席网页专项。
- **启动与观察**　在仓库根目录分别执行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3` 和 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页进入“全局事件通知”，按手测表依次触发四种基地控制和两条前哨通知。第六条到达后首行应是“红方前哨站被摧毁”，末行是“红方基地阵地 · 蓝方临时控制”。再发五条前哨，独立基地行仍应保留。切到下一局后等待首条新通知。[六次操作、蓝席配置和停止步骤](../../simulator/scripts/README.md#手测本局前哨与基地通知历史t-025)
- **L1 独立契约与状态**　四个手写的 7/8 报文与 Python 编解码、Release C++ 解码全部一致。C++ 拒绝缺参、空串、非法范围、错误类型及截断五个输入。工作区 `.\scripts\build.ps1 -Configuration Release` 构建通过，Release CTest 13/13 和 `.\scripts\check-basic-data.ps1 -Configuration Release -SkipBuild` 通过。会话检查含身份过期、局号缺失或为零、六条淘汰和独立最近值。[逐包结果](../../logs/t025-base-history/base-bytes.json) · [构建](../../logs/t025-base-history/build.log) · [全部 CTest](../../logs/t025-base-history/ctest.log) · [跨语言检查](../../logs/t025-base-history/wire.log)
- **L2 模拟器与启停**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_outpost_events` 通过 13 项，包括真实本机 Broker、两座基地的四种发布、非法参数、错误局次和发布失败。另在独立端口用正常 `start.ps1`、`check.ps1 -Runtime`、`stop.ps1` 验证红 3 的连接、网页中的两座基地选项与健康信息，结束后 HTTP/MQTT 端口可重新绑定。[专项日志](../../logs/t025-base-history/simulator.log) · [启停与资源回收](../../logs/t025-base-history/launch.json)
- **L3 真实 Qt 工作台**　`.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser` 从真实 Edge 表单经过 Broker 到达正常 Release 工作台。红 3、蓝 103 各验两座基地的四种变化。两席共 46 次网页操作、38 条模拟器事件和 83 次窗口观察；四次连接均按 QoS 1 精确订阅十个主题，事件发布均为非保留 QoS 0，步兵业务发布为零。专项逐行核对第六条、连续混排、五条前哨挤出全部基地记录、非法参数、静默、换局、身份错配、断线重订阅和手动停止。两席都保留了被挤出的最近基地变化“蓝方基地阵地 · 蓝方完全控制”，退出后已回收测试窗口与服务。[两席逐行对照](../../logs/t025-base-history/workspace-qt.json) · [网页与窗口汇总](../../logs/check-outpost-stopped-20261204-125501-953839/summary.json) · [实际报文](../../logs/check-outpost-stopped-20261204-125501-953839/broker.json)
- **独立交付版本与手测复验**　以开工时的 `0879ea8` 单独检出源码，只叠加本轮十个文件。Release 全量构建、CTest 12/12、跨语言检查和模拟器事件专项 13/13 通过。工作区多出的一项 CTest 来自开工前已有的改动。在这份独立构建上照手测表分别为红 3、蓝 103 各点击六次。两席第六条后的五行逐字相同，前哨最新值停在第 4 条、基地停在第 6 条；五条前哨替换全部列表后，基地最新值仍然可见。换局、下一条重新填入、零业务发布和正常退出均通过。手测复验脚本初次从 Broker 入站摘要读取了仅出站记录包含的负载字段而中止；改为从入站核对消息数与包头、从发往席位的记录核对字节，两席从新会话完整复验通过。[独立构建](../../logs/t025-base-history/delivery-build.log) · [CTest](../../logs/t025-base-history/delivery-ctest.log) · [跨语言](../../logs/t025-base-history/delivery-wire.log) · [模拟器](../../logs/t025-base-history/delivery-simulator.log) · [首轮辅助脚本记录](../../logs/t025-base-history/delivery-handtest-first.log) · [六步手测的两席实测结果](../../logs/t025-base-history/delivery-qt/summary.json)
- **L4 官方与机器人**　获准的步兵席、裁判系统当局通知和机器人现场本轮未提供，实际赛事收报和权限仍未验证。需要在获准席位对照官方记录核对通知顺序、颜色与局次。相关条目为 [P-007 席位授权](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 和 [P-009 MQTT 等级](09_Open_Questions.md#p-009mqtt-消息的实际-qos)。没有新增规则或协议疑问，P-001 至 P-003 的列表和身份处理均不在本切片内。完整 REQ-025 尚余八类事件、完整历史及去重，当前需求统计仍为 7/36/37。

- **规划与提交**　07 补充本段依赖与范围，08 补充基地历史验收，09 在 P-009 下追加本轮抓包，11 更新会话历史职责，12 更新手测入口，13 更新当前状态和下一小步。保留 02、07、08 的历史审计状态。代码、检查及手测指南已提交并推送，两端 `main` 同为 `e45f34f`，开工前已有的 26 项改动仍保留在工作区。规划及本机证据遵循仓库既有忽略规则，手测指南随代码分发。[本轮提交](https://github.com/zwz-2021/RM27_Client/commit/e45f34fe094f8b6df12a7b729ce8d0e399409c4f) · [交付范围与原改动核对](../../logs/t025-base-history/isolation.json) · [远端主线核对](../../logs/t025-base-history/git.json)

### 2026-12-03 T-025 前哨阵地控制变化加入本局历史

- **目标与依据**　S6 / REQ-025 / T-025 / AT-025。复用事件 5、6 的现有订阅、校验、模拟器网页触发和 T-015 的身份、局次、连接清理。固定通信协议阅读器第 48 页表 2-1、第 58–59 页 §2.2.7 规定服务器触发下发 `Event`，最高 QoS 1。字段 1 为可选 int32，5、6 分别指红、蓝前哨阵地；字段 2 为可选字符串，两个编号的 `"1"` 至 `"4"` 分别为红临时、红完全、蓝临时、蓝完全。本条没有数组、单位、固定包长、事件序号或时间戳。五条及旧到新的排列为本地展示选择。规则手册第 29 页 §3.3.1 限定为己方可获取的赛事信息。[固定资料、指纹与相关条款](../../logs/t025-control-history/sources.json)
- **实际改动**　会话把有效的阵地变化与前哨停转、摧毁追加到同一份历史。两处阵地的颜色及控制方取自报文，只有对方停转的颜色随接收席位变化。列表与“最近一次前哨阵地控制变化”共用同一套解释。列表满后淘汰首条，各类最近通知独立保留。工作台采用“本局前哨通知（最近 5 条，旧到新）”标题。模拟器、网页及线上协议复用原有接口。
- **启动与手测**　在项目根目录分两个 PowerShell 窗口执行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3` 和 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。在网页交错触发六条前哨通知，第六条到达后应依序显示第 2–6 条。切到新局应显示“未收到”，下一条有效通知从第一行开始。[六步表、两席与停止方法](../../simulator/scripts/README.md#手测本局前哨通知历史t-025)
- **独立契约和状态（L1）**　两座阵地的八种组合、红蓝摧毁以及省略或显式空串的停转共 12 个手写报文，Python 编解码和实际 Release C++ 解码均符合预期。C++ 拒绝 6 个坏包。会话测试覆盖身份过期暂停追加、局号暂缺或为零保留、五条容量、独立最近值及清理。[逐个报文的实际结果](../../logs/t025-control-history/independent-wire.json) · [工作区构建](../../logs/t025-control-history/workspace-build.log) · [工作区 CTest 13/13](../../logs/t025-control-history/workspace-ctest.log) · [跨语言检查](../../logs/t025-control-history/workspace-wire.log)
- **模拟器与服务（L2）**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_outpost_events` 在工作区与独立交付源码均通过 13 项，覆盖正常发包、重复设置及发布失败后的重试。用临时本机 Broker 和端口，分别执行正常的 `start.ps1`、`check.ps1 -Runtime`、`stop.ps1`。确认 MQTT 握手、红 3 的 HTTP 健康信息和阵地表单。停止后服务进程退出，两个端口均可重新绑定。[事件专项](../../logs/t025-control-history/clean-simulator.log) · [启停与资源回收](../../logs/t025-control-history/launch.json)
- **真实步兵工作台（L3）**　用 `.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser`，由真实 Edge 网页触发，经过本地 MQTT Broker 和正常启动脚本到达 Qt 工作台。红 3、蓝 103 各验两座阵地的全部四种控制参数，共 38 次网页操作、30 条模拟器事件和 71 次真实窗口观察。四次连接各精确订阅十个主题，模拟器事件均为非保留的 QoS 0，步兵业务发布为零。核对六条逐条显示，另注入十包连续混排并再用五包挤出阵地记录，三条最近通知仍独立正确；坏包、其他事件、身份错配、换局、重连和停止各有窗口观察。蓝 103 的截图可同时读出五行及最近一次阵地变化。[第六条时两席的五行文字](../../logs/t025-control-history/workspace-qt/cross-check.json) · [专项原始记录](../../logs/t025-control-history/workspace-qt/summary.json) · [蓝席窗口截图](../../logs/t025-control-history/history-window.png)
- **官方设备与实机（L4）**　没有获准的 RM27 步兵席、官方裁判通知记录和机器人，本轮未验证。现场可对照实际裁判通知核对席位颜色、接收顺序及换局。沿用 [P-007 席位授权](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 与 [P-009 MQTT 等级](09_Open_Questions.md#p-009mqtt-消息的实际-qos)，没有新增协议疑问。P-001 至 P-003 未涉及。REQ-025 整体仍为部分完成，统计为 7 项已完成、36 项部分完成、37 项未实现。下一步见页首。
- **独立交付版本**　从开工时本地与 GitHub 的 `55e8112` 单独检出源码，只加入本轮八份文件的改动。Release 全量构建、CTest 12/12、跨语言契约和红蓝两席的真实 Edge → Broker → Qt 专项通过。两套源码的 38 次网页操作、30 条事件、71 次窗口观察及两席第六条到达后的逐行文字一致。工作区多出的一项 CTest 来自开工前已有改动。[独立构建](../../logs/t025-control-history/clean-build.log) · [CTest](../../logs/t025-control-history/clean-ctest.log) · [字节检查](../../logs/t025-control-history/clean-wire.log) · [交付版两席结果](../../logs/t025-control-history/delivery-qt/cross-check.json)
- **上轮通用 MQTT 告警跟进**　两套源码分别运行 `.\scripts\check-mqtt-receive.ps1 -Configuration Release -SkipBuild -Cycles 100`。工作区 22 个场景、交付版本 19 个场景均通过；工作区 Broker 另外记录一次等待 QoS 1 确认超时，交付版本的本次运行未出现该告警。追加带逐连接追踪的独立复现：在一次 200 次启停中，Broker 先观察到第 119 条连接关闭，1.345 毫秒后才对该连接开始发送模块状态（包 7），约 5 秒后报告超时；第 120 条连接正常确认。工作区原日志缺少下发包号对应的连接，原告警的包 2 不能精确归因。前哨事件专项全程使用非保留的 QoS 0。此项属本机测试环境观察，未修改线上通信。[工作区 100 次启停](../../logs/t025-control-history/workspace-mqtt-summary.json) · [交付版本 100 次启停](../../logs/t025-control-history/clean-mqtt-summary.json) · [逐连接诊断及复现条件](../../logs/t025-control-history/puback-analysis.json)
- **规划与提交**　更新 07 任务拆分、08 验收、09 的 P-009 实测、11 会话及展示、12 手测入口和本记录。02、07、08 的带日期历史审计列保留原状。代码、测试及随代码分发的手测指南共 8 份文件，已提交并推送至 GitHub；本地及远端 `main` 均为 `0879ea8`。开工前 26 项改动均保留。规划与本机日志沿用仓库的 Git 忽略规则。[提交](https://github.com/zwz-2021/RM27_Client/commit/0879ea847273f46d0907f1f9a3b2bebb0c4ecec3) · [交付内容与原改动校验](../../logs/t025-control-history/isolation.json) · [远端核验](../../logs/t025-control-history/git.json)

### 2026-12-03 T-025 步兵本局最近五条前哨通知

- **目标与依据**　S6 / REQ-025 / T-025 / AT-025。依赖已有的事件 2、12 订阅、编解码、网页发布和 T-015 席位与局次识别。固定通信 PDF 阅读器第 48 页表 2-1、第 58–59 页 §2.2.7 定义服务器触发下发 `Event`，最高 QoS 1。字段 1 是可选 int32 编号，字段 2 是可选字符串。事件 2 的 `"11"`、`"111"` 表示红、蓝前哨被摧毁；事件 12 无参数，表示接收方的对方前哨停转。本条没有数组、单位、固定包长、比赛时间或事件流水号。五条容量与旧到新排列是客户端显示选择。[四份固定 PDF 的页码、指纹与字节样本](../../logs/t025-outpost-history/sources.json)
- **改动与操作反馈**　接收会话把每条有效停转、摧毁通知追加到同一份有界列表。第六条到达后移除最旧一条，停转和摧毁各自的“最近一次”仍可查看。匹配身份前显示“等待本机器人身份”，匹配后的空列表显示“未收到”。其他事件、坏包或静默保留列表；同一身份过期期间暂停追加。明确换局、身份缺失或错配、断线重连及停止时清空。收到相同内容的有效消息可逐条显示，完整去重策略另验。模拟器、网页和协议定义复用已有正常入口。
- **启动与预期**　根目录分两个 PowerShell 窗口运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3` 和 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。在网页依次发红摧毁、蓝停转，再交替发蓝、红、蓝、红摧毁。第六条到达后，五行应以蓝停转开头、红摧毁结尾。切换局次后清空。[完整手测、自动复验与停止命令](../../simulator/scripts/README.md#手测本局前哨站通知历史t-025)
- **工作区独立检查（L1）**　Release 构建及 CTest 13/13 通过。会话检查覆盖第六条挤出最旧记录、报文字段存在性、过期身份暂停追加、局号暂缺或为零保留历史、匹配身份与会话恢复。运行 `.\scripts\check-basic-data.ps1 -Configuration Release -SkipBuild`，用手写的红蓝摧毁、无参数及显式空串停转样本核对编解码。[构建](../../logs/t025-outpost-history/workspace-build.log) · [CTest](../../logs/t025-outpost-history/workspace-ctest.log) · [跨语言字节检查](../../logs/t025-outpost-history/workspace-wire.log)
- **模拟器与服务（L2）**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_outpost_events`，事件专项 13 项通过，覆盖实际发包、同局重复设置停转、发布失败和重试。用独立 Broker 和临时端口实测正常启动脚本，健康页报告红 3 已连 MQTT；停止后 HTTP 和 MQTT 两端口均可重新绑定。[事件专项](../../logs/t025-outpost-history/clean-simulator.log) · [启停与端口](../../logs/t025-outpost-history/launch.json)
- **真实工作台（L3）**　用 `tests/check_outpost_stopped.py --configuration Release --browser` 运行真实 Edge、Broker 和正常启动的 Qt 客户端。红 3、蓝 103 共 26 次网页操作、53 次窗口观察。检查每一条的位置、列表满后的淘汰、八包连续交错到达、坏包隔离、换局、身份错配、重连和停止。四次连接均按 QoS 1 精确订阅十个主题，模拟器共发布 18 条非保留的 QoS 0 事件，两席业务发布为零。实际截图可完整看到标题和五行文字。[窗口与报文](../../logs/t025-outpost-history/workspace-qt/summary.json) · [窗口和端口回收](../../logs/t025-outpost-history/workspace-qt/cross-check.json) · [工作台截图](../../logs/t025-outpost-history/full-history-103.png)
- **实际手测入口**　在原工作区按指南启动红 3 模拟器。Docker Broker 监听 3333，网页监听 8000，`.\simulator\scripts\check.ps1 -Runtime` 的 MQTT 握手和 HTTP 健康检查通过。结束后停止模拟器，将原来已停止、本次复用的 Broker 恢复到启动前状态；两个默认端口均已释放。[默认端口的启停结果](../../logs/t025-outpost-history/manual-default.json)
- **独立提交版本与回归**　以主线 `7cd7b66` 为底只叠加本轮 9 份文件，从单独的源码目录全量构建 Release。CTest 12/12、跨语言契约、事件单侧 13 项和真实 Edge 到红蓝 Qt 专项通过，与原工作区的通知顺序和发包数一致。工作区多出的 CTest 来自开工前已有改动。两套源码各运行一次 `.\scripts\check-mqtt-receive.ps1 -Configuration Release -SkipBuild -Cycles 100`，工作区 22 个场景、独立版本 19 个场景均通过。独立版本的通用回归中，测试 Broker 另有一次等待 QoS 1 确认超时的日志；前哨历史专项两次均通过，捕获的模拟器事件均为 QoS 0。[独立构建](../../logs/t025-outpost-history/delivery-build.log) · [CTest](../../logs/t025-outpost-history/delivery-ctest.log) · [契约](../../logs/t025-outpost-history/delivery-wire.log) · [独立版本真实窗口](../../logs/t025-outpost-history/qt/summary.json) · [工作区 MQTT](../../logs/t025-outpost-history/workspace-mqtt-summary.json) · [独立版本 MQTT](../../logs/t025-outpost-history/delivery-mqtt-summary.json) · [回归原始日志](../../logs/t025-outpost-history/delivery-mqtt.log)
- **现场（L4）与剩余范围**　官方设备、获准步兵席位和机器人实机未验证。有相应条件后，现场对照同局裁判通知，核对两方颜色、顺序和换局清空。沿用 [P-007 席位授权](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)、[P-009 QoS](09_Open_Questions.md#p-009mqtt-消息的实际-qos)，没有新增协议疑问。P-001 至 P-003 的特殊约定未用于本轮历史。REQ-025 仍为部分完成，尚余八类事件、完整历史和去重。下一段见页首。
- **规划和提交**　更新任务拆分（07）、分层验收（08）、QoS 复验范围（09）、状态清理说明（11）、启动指南（12）和本记录（13）。代码、检查及手测指南共 9 份文件，已推送至 GitHub。本地与远端 `main` 均为 `55e8112`。将开工前的 26 项改动重新叠加到提交树后，与实际工作区逐文件一致。规划与运行证据按既有 Git 忽略规则保存在本机，临时验收工作区已回收。[提交](https://github.com/zwz-2021/RM27_Client/commit/55e81124c2f67859ade3f97714a917cab68dd49d) · [差异校验](../../logs/t025-outpost-history/isolation.json) · [本地和远端版本](../../logs/t025-outpost-history/git.json)

### 2026-12-03 T-025 步兵对方前哨站停转通知

- **目标和依据**　S6 / REQ-025 / T-025 / AT-025。复用 T-015 的静态身份、局次及连接清理和已有 `Event` 订阅。通信 PDF 第 48 页表 2-1、第 58–59 页 §2.2.7 定义服务器向终端触发下发的消息，最高 QoS 1。字段 1 为可选 int32 事件编号，字段 2 为可选字符串。事件 12 无参数、单位、数组或固定包长。比赛规则第 96–97 页规定已停转的前哨装甲当局不会再转。对照 RM26 网页及服务发现原按钮按所选阵营发送，但重复操作会重复提交。[四份本地 PDF 核对](../../logs/t025-stopped/sources.json) · [协议契约](../../libs/protocol/CONTRACT.md)
- **实际改动**　红 3 收到事件 12 显示“蓝方前哨站停转”，蓝 103 显示“红方前哨站停转”，与最近一次摧毁通知分别保存。网页的停转按钮和数字状态设置共用同一局的停转记录，区分己方、首次对方、重复、不可恢复旋转及提交失败。自动演示按实际停转转换发包，未提交成功时可在有效局次和席位手动重试。换局、换身份或前哨被摧毁会取消过时的待提交通知。
- **复核修复**　复现过红 3 切蓝 103 时事件抢在蓝方静态身份之前下发，旧红席会误判颜色。现由同一把发布锁处理切席和发送，新席首份匹配静态身份经 Broker 确认后才允许提交通知。另在真实网页发现成功停转后数字框还显示 1，已同步当前值并标明拟设置值。[模拟器故障与身份顺序检查](../../logs/t025-stopped/final-simulator.log)
- **启动和预期**　根目录运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另开 PowerShell 运行 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。在网页“前哨站血量”先选红方点停转，Qt 应仍为“未收到”；改选蓝方再点，Qt 显示蓝方停转。换局清空；切到蓝 103 可核对相反视角。[完整手测及停止步骤](../../simulator/scripts/README.md#手测对方前哨站停转通知t-025)
- **独立契约和状态（L1）**　核对手写报文 `08 0C` 和 `08 0C 12 00`，两者均无业务参数，解析保留原字段存在性。非空（含空格）、参数类型错误和截断均拒收。工作区和独立提交版本都构建了 Release，CTest 分别通过 13/13、12/12，两个版本的 `scripts/check-basic-data.ps1 -Configuration Release -SkipBuild` 均通过。工作区多出的 CTest 来自开工前已有的改动。[工作区 CTest](../../logs/t025-stopped/workspace-ctest.log) · [提交版本 CTest](../../logs/t025-stopped/clean-ctest.log) · [跨语言检查](../../logs/t025-stopped/clean-wire.log)
- **模拟器和服务（L2）**　独立版本事件专项 13 项通过。真实 Broker 验证手动首次停转、自动演示及等待新身份确认后的重试均收到 `08 0C`、QoS 0、非保留。另有模块、受伤、复活及全局机制 20 项回归通过。通用 smoke 通过；正常启动和停止脚本通过，HTTP/MQTT 两个临时端口均已释放。[专项](../../logs/t025-stopped/final-simulator.log) · [相关回归](../../logs/t025-stopped/clean-related.log) · [通用 smoke](../../logs/t025-stopped/delivery-smoke.log) · [启停与端口](../../logs/t025-stopped/launch.json)
- **真实 Qt 闭环（L3）**　独立 Release 运行 `tests/check_outpost_stopped.py --configuration Release --browser`。真实 Edge、模拟器、Broker 和两席 Qt 窗口共做 12 次状态操作，只有首次对方停转及换局后重新设置产生通知，两席各 2 条。红席 19 次、蓝席 16 次窗口观察覆盖坏包、停转与摧毁并存、身份错配、换局、重连和停止。4 次连接均对十个主题精确订阅 QoS 1，步兵业务发布总数为 0。[实测汇总](../../logs/t025-stopped/qt/summary.json) · [抓包](../../logs/t025-stopped/qt/broker.json) · [红席](../../logs/t025-stopped/qt/3/window.jsonl) · [蓝席](../../logs/t025-stopped/qt/103/window.jsonl)
- **现场与剩余范围（L4）**　官方设备、获准步兵席位及机器人实机未验证，现场须按局次核对裁判通知和两席实际显示。涉及 [P-009 的 QoS](09_Open_Questions.md#p-009mqtt-消息的实际-qos) 和 [P-007 的现场授权](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)，无新增协议疑问；P-001 至 P-003 的限定办法未用于本消息。REQ-025 仍部分完成，尚余八类事件以及完整历史和去重。下一步见页首，本轮更新规划 03、07、08、09、11、12、13。

- **回归与提交**　独立版本运行 `.\scripts\check-mqtt-receive.ps1 -Configuration Release -SkipBuild -Cycles 100`，19 个场景通过，含 100 次启停。23 个本轮文件已提交并推送，本地与 GitHub 的 `main` 同为 `7cd7b66`。将开工前 26 项改动重新叠加到提交版本，逐文件与原工作区一致。规划和运行证据按既有 Git 忽略规则保存在本机，手测指南随代码提交。[MQTT 回归](../../logs/t025-stopped/mqtt-summary.json) · [差异隔离](../../logs/t025-stopped/isolation.json) · [Git 核对](../../logs/t025-stopped/git.json) · [提交](https://github.com/zwz-2021/RM27_Client/commit/7cd7b6666c42f8f994f4ac3d560f661afb2ff596)

### 2026-12-03 T-025 步兵前哨站被摧毁通知

- **目标和依赖**　S6 / REQ-025 / T-025 / AT-025，复用 T-015 的局次、身份和连接清理。通信 PDF 第 48 页表 2-1 与第 58–59 页 §2.2.7 定义服务器触发下发 `Event`，最高 QoS 1。字段 1 是可选 int32，字段 2 是可选 string。事件 2 的参数 `"11"` 和 `"111"` 分别表示红、蓝前哨站。本条没有数组、固定包长或周期。规则 §5.6.1（PDF 第 95 页）规定前哨满血 1000，阵地归属改变后的重建另有条件。客户端收到事件 2 才显示摧毁。[固定本地资料核对](../../logs/t025-destroyed/sources.json)
- **实际改动**　工作台单独保存本局最近一次被摧毁的前哨颜色。独立通知表单、手动调血和自动演示都能发布。前哨满血改为 1000，半血为 500。重复归零时网页提示未触发，手动归零发布失败时保留原血量以便重试，更新后即时广播给已打开的网页。演示按实际血量变化发包，人工恢复后再归零也会再发一条。
- **修复遗留问题**　原演示生成八个样本，内部状态有十二个槽，开位置或血量演示都会在首帧失败。按已有样本的机器人编号更新对应槽，保留其余槽，默认网页演示现可跑完。演示的网页位置动画不再连带发布旧十二项雷达报文。P-001 的八项正式收发由 T-044 继续。另在复验中发现并修复模拟器初始化错误和手工改血量绕过即时广播的问题。[问题记录](09_Open_Questions.md#已澄清的定义与普通实现问题)
- **启动与手测**　根目录运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另开窗口运行 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页前哨站血量区选红方，点“满血”“摧毁”，再对蓝方重复。Qt 应依次显示红、蓝前哨站被摧毁，阵地控制变化可独立更新。切到另一局后，两行应回到“未收到”。[详细步骤、自动复验命令和停止方法](../../simulator/scripts/README.md#手测前哨站被摧毁通知t-025)
- **独立契约与状态（L1）**　工作区及仅含本轮改动的提交版本均构建 Release。工作区 CTest 13/13，提交版本 12/12，两版 `scripts/check-basic-data.ps1 -Configuration Release -SkipBuild` 通过。手写红、蓝字节样本与 C++、Python 编解码核对，覆盖缺参、非法编号、错误类型、截断及单独收到零血量。会话检查包括身份错配和换局。本轮工作区另有开工前的 CommonCommand 测试。[工作区 CTest](../../logs/t025-destroyed/workspace-release-ctest.log) · [提交版本 CTest](../../logs/t025-destroyed/clean-ctest.log) · [跨语言及网页广播](../../logs/t025-destroyed/delivery-wire.log)
- **模拟器和服务（L2）**　事件专项 11 项通过。在独立 Broker 核对共 27 条预期 `Event`，其中事件 2 共 8 条，来自直接通知 2 条、手动改血 4 条、演示归零 2 条。最后一次是人工恢复后演示再次归零。包头均为 QoS 0、非保留，回归覆盖关闭事件或血量、MQTT 断开和失败重试。另有相关单侧 33 项及通用 smoke 通过。正常启动、健康接口、停止和两端口回收均实测通过。[事件专项](../../logs/t025-destroyed/delivery-simulator.log) · [相关回归](../../logs/t025-destroyed-simulator-regression.log) · [通用 smoke](../../logs/t025-destroyed/clean-smoke.log) · [启停](../../logs/t025-destroyed/launch.json)
- **真实网页、MQTT、Qt（L3）**　从正常启动入口运行红 3 步兵窗口。真实 Edge 交错提交两方通知和阵地变化。五次血量操作产生三条通知，重复写零和恢复满血各零条。坏包和静默保留有效值，换局、重连、停止重开清理。三次连接均按 QoS 1 精确订阅十个主题，步兵业务发布为零。另从默认选项启动网页快速演示并跑完 90 秒比赛时间，蓝方摧毁通知在 Broker 入站和到窗口的出站各一条，旧雷达主题零条。[窗口与抓包](../../logs/t025-destroyed/qt/summary.json) · [整局网页演示](../../logs/t025-destroyed/quick-demo-final/summary.json) · [临时端口回收](../../logs/t025-destroyed/quick-demo-final/ports-released.json)
- **现场和剩余范围（L4）**　官方设备、获准步兵席和机器人实机未验证。条件具备后，按局次对照裁判系统的两方摧毁记录和窗口。REQ-025 尚余九类通知、完整历史及去重。涉及 P-009 的 QoS 和 P-001 的演示边界。P-002、P-003 的既有工作保持原状态。本轮未新增协议疑问；另登记基地满血旧值，留给 T-017。更新规划 03、07、08、09、11、12、13。规划与运行证据按仓库现行忽略规则在本机保存，手测指南随源代码提交。

- **提交、回归及隔离核对**　工作区 Debug 构建通过，契约与会话两项检查通过。提交版本用 `scripts/check-mqtt-receive.ps1 -Configuration Release -SkipBuild -Cycles 100` 通过 19 个 MQTT 场景，含 100 次启动和停止。24 个本轮文件已提交并推送到 `main`，本地与远端同为 `6d9e0db`。将开工前 26 项改动重新叠加到提交树后，与实际工作区逐文件一致。[Debug 专项](../../logs/t025-destroyed/workspace-debug-event.log) · [MQTT 回归](../../logs/t025-destroyed/mqtt-summary.json) · [差异隔离](../../logs/t025-destroyed/isolation.json) · [Git 核对](../../logs/t025-destroyed/git.json) · [本轮提交](https://github.com/zwz-2021/RM27_Client/commit/6d9e0db197eba2afedf0db0ff05791b27978a134)

### 2026-12-03 T-025 步兵工作台大能量机关成功激活结果

- **本轮范围**　S6 / REQ-025 / T-025 / AT-025，复用 T-015 的订阅、身份匹配和局次清理。固定通信 PDF 第 48 页表 2-1、第 58–59 页 §2.2.7 定义服务器触发发送的 `Event`，最高 QoS 1。第 1 字段为可选 int32 编号，第 2 字段为可选 string 参数。事件 3 在大机关成功激活时报告灯臂数、平均环数，参数以英文逗号分隔。规则 §5.6.3 表 5-22/23（PDF 第 99–100 页）给出成功臂数 5–10、平均环数 1–10。消息没有数组、固定包长或定时刷新要求。[本地资料核对](../../logs/t025-result-sources.json)
- **可见改动**　步兵工作台增加“最近一次大能量机关成功激活结果”。完整有效时一起更新两项；静默或坏包保留上一份有效结果，明确换局、身份错配、断线和停止时清理。网页编辑两项指标时仅保存草稿，完成大机关时提交事件 3 和 4，小机关完成只提交事件 4。移除了小机关自动演示中的旧成绩。数字按十进制校验；若仅第一条发布成功，网页说明已提交的部分，原值重试只补第二条。切换阵营会重新显示该队草稿并清除上一队的回执。
- **手动复现**　在仓库根目录运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另一个 PowerShell 运行 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页选大机关、开始激活、输入 7 臂和 8.25 环，点完成后，Qt 应同时显示两项。改为小机关再完成，应只更新大小。换局后等待本局的新结果。[手测步骤及自动复验命令](../../simulator/scripts/README.md#手测大能量机关成功激活结果t-025)
- **独立契约和状态（L1）**　工作区 Debug、Release 均完成构建，各 13/13 项 CTest 通过，两版 `scripts/check-basic-data.ps1 -SkipBuild` 通过。独立提交版本另行构建 Release，12/12 项 CTest 和跨语言检查通过。用手写字节验证协议示例 `10,9.6`、端点、长小数、科学计数、错误格式与截断，并检查结果与另外三行互不覆盖、身份错配和换局清理。首次重建时专项窗口正在运行，脚本按预期阻止覆盖可执行文件；关闭专项窗口后已完成最终重建。[Debug](../../logs/t025-result-debug-final-ctest.log) · [Release](../../logs/t025-result-release-ctest.log) · [独立 Release](../../logs/t025-result-clean-ctest.log) · [跨语言](../../logs/t025-result-clean-wire.log)
- **模拟器和网页（L2）**　工作区 40 项相关检查通过，独立提交的 37 项通过。真实 Broker 记录大机关的两条非保留 QoS 0 报文；仅编辑、小机关和小机关演示均未产生事件 3。单侧故障注入覆盖第二条提交失败、重试只补一条和换局丢弃旧重试。真实 Edge 复核发现并修复了切队后显示上一队回执的问题；直接从输入框点击完成可保留 `8.250` 原文，越界长小数会得到错误提示。正常启停脚本已在临时端口实际启动红 3 服务，健康接口列出事件 3–8，结束后两端口释放。模拟器通用 smoke 通过。[单侧](../../logs/t025-rune-result-simulator.log) · [浏览器复验](../../logs/t025-rune-form.log) · [独立回归](../../logs/t025-result-clean-simulator.log) · [启停](../../logs/t025-result-launch.json) · [通用 smoke](../../logs/t025-result-workspace-smoke.log)
- **真实 Qt（L3）**　独立 Release 运行 `tests/check_outpost_event.py --configuration Release --browser`。真实 Edge 完成 10 次事件表单操作和 5 次机关面板操作，包括从输入框直接点击完成，以及拒绝 `10.00000000000000001`。静默前共 13 条非保留 QoS 0 通知，47 次 Qt 窗口观察，换局、坏包、静默、重连和停止重开均通过。三次连接各按 QoS 1 精确订阅 10 个主题，步兵业务发布为零，窗口正常关闭。工作区调试时修正了入站计数与出站字节的检查来源，并在原 12 秒期限内重试 Windows 偶发的界面读取失败。[独立抓包及汇总](../../logs/t025-result-clean-qt/summary.json) · [窗口读数](../../logs/t025-result-clean-qt/window.jsonl) · [关闭记录](../../logs/t025-result-clean-qt/closed.json)
- **设备与需求边界（L4）**　官方设备、步兵席位授权及机器人现场未验证，需在获准席位用裁判记录逐项对照。沿用 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 和 [P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos)。未新增规则或协议疑问，P-001–003 的指定处理未涉及。整项 REQ-025 尚余 10 类通知、完整历史和去重，总体需求状态为 7/36/37。下一段为页首的事件 2。
- **提交与规划**　独立提交版本再运行 `.\scripts\check-mqtt-receive.ps1 -Configuration Release -SkipBuild -Cycles 100`，完整 19 个场景通过。代码、检查及手测指南共 26 个文件已提交并推送，本地与 GitHub `main` 均为 `944a57c`。将开工前 26 项改动重新叠加到提交树后，与实际工作树的内容逐文件一致。已更新规划 03、07、08、09、11、12、13；规划和运行证据依照仓库既有忽略规则保存在本机。[完整回归](../../logs/t025-result-clean-mqtt/summary.json) · [隔离核对](../../logs/t025-result-baseline/isolation.json) · [Git 核对](../../logs/t025-result-git.json) · [提交](https://github.com/zwz-2021/RM27_Client/commit/944a57cad601cecea7706d0c42303ab4f540d44c)

### 2026-12-03 T-025 步兵工作台能量机关已激活通知

- **目标及依据**　S6 / REQ-025 / T-025 / AT-025 的第三段，依赖现有 T-015 身份匹配、订阅和局次清理。固定通信 PDF 第 48 页表 2-1、第 58–59 页 §2.2.7 定义服务器向自定义终端触发发送 `Event`，最高 QoS 1。字段 1 为可选 int32 编号，字段 2 为可选 string 参数。事件 4 只定义机关大小。对照通信第 72–73 页 §2.2.27 及规则 §5.6.3（第 98–102 页），区分开始激活和已激活。四份固定 PDF 指纹已核对。[本地资料](../../logs/t025-rune-sources.json)
- **实现与手测**　网页“全局事件通知”可选小、大机关，客户端分别显示“小能量机关已激活”和“大能量机关已激活”。只更新本局最近一次机关通知，前哨和基地保留各自的记录。错参或静默保留有效通知，明确换局、身份错配和会话结束清理。修复旧演示把已激活写成正在激活、未实际发布事件 4 的问题。旧机关面板完成激活时检查局次和发送结果，已完成时再次点击会给出提示。根目录先运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另开窗口运行 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。[手测及停止步骤](../../simulator/scripts/README.md#手测能量机关已激活通知t-025)
- **独立契约与状态（L1）**　工作区 Debug、Release 构建成功，各 13/13 项 CTest 通过；两版 `scripts/check-basic-data.ps1 -SkipBuild` 通过。两份手写报文分别核对编码、解码和机关大小，另有九份事件 4 异常样本，覆盖缺参、空串、多位数、错误类型和截断等。会话检查覆盖身份和局次边界。首次 Debug 检查开始过早，一个仍在链接的测试程序被 Windows 锁定。等待构建完成后重跑全套，通过。[首次 Debug 检查](../../logs/t025-rune-debug-ctest.log) · [最终 Debug](../../logs/t025-rune-debug-ctest-final.log) · [Release](../../logs/t025-rune-release-ctest.log) · [跨语言字节](../../logs/t025-rune-debug-wire.log)
- **模拟器与网页（L2）**　模拟器专项及相关回归 42 项通过，独立 Broker 核对 18 条预期通知，包括大小机关、旧面板完成、新局首次完成和自动演示；报文均为 QoS 0、关闭保留。只开启“赛事事件”的演示已走实际 MQTT。错误参数、断线、重复完成或关闭演示事件时核对发送数。真实 Edge 实测旧表单指引及两处 MQTT 离线提示，离线点击后的机关状态逐字段一致。正常脚本启停红 3 和健康接口通过，临时 HTTP、MQTT 端口均已释放。[模拟器检查](../../logs/t025-rune-simulator.log) · [网页离线](../../logs/t025-rune-web-offline.json) · [启停](../../logs/t025-rune-launch.json)
- **实际 Qt（L3）**　运行 `.\simulator\.venv\Scripts\python.exe tests/check_outpost_event.py --configuration Release --browser`。真实 Edge 十次点击对应十条预期报文，红 3 正常工作台完成 36 次窗口观察，包含三类并存、静默、非法报文、换局、自动重连和停止重开。三次连接都按 QoS 1 订阅同一组十个主题，步兵业务发布 0 次，窗口正常关闭。[抓包与汇总](../../logs/check-outpost-event-20261203-185901-932939/summary.json) · [窗口读数](../../logs/check-outpost-event-20261203-185901-932939/window.jsonl) · [关闭记录](../../logs/check-outpost-event-20261203-185901-932939/closed.json)
- **问题、现场与余项（L4）**　[P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 的官方接入、裁判现场通知与机器人实机未验证，须在获准的步兵席对照裁判记录。沿用 [P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos) 的 QoS 上限，无新增协议疑问。P-001 至 P-003 的名单及角色解释未变。上一轮记录的[自动演示位置 8/12 项不一致](09_Open_Questions.md#已澄清的定义与普通实现问题)仍归 T-062/064，可关闭位置、血量单独验事件。整项尚余 11 类通知、历史容量和去重，需求总数保持 7/36/37。下一小步为本页顶部的事件 3。

- **独立提交与规划**　从主线 `bdf76db` 单独验证本轮 23 个文件。独立 Release 构建、12/12 项 CTest、跨语言字节、34 项模拟器检查、真实 Edge → MQTT → Qt 专项全部通过。完整 MQTT 回归 19 个场景通过，含 100 次启停。本地与 GitHub `main` 已核对为 `59accff`，工作区原有 26 项未提交改动逐文件保留。[构建](../../logs/t025-rune-clean-build.log) · [CTest](../../logs/t025-rune-clean-ctest.log) · [字节](../../logs/t025-rune-clean-wire.log) · [模拟器](../../logs/t025-rune-clean-sim.log) · [Qt](../../logs/t025-rune-clean-qt/summary.json) · [MQTT 回归](../../logs/t025-rune-clean-mqtt/summary.json) · [原改动核对](../../logs/t025-rune-isolation.json) · [Git 核对](../../logs/t025-rune-git.json) · [提交](https://github.com/zwz-2021/RM27_Client/commit/59accff5fdd4601ed2408c7b5deadf5e9d252c57)。本轮更新 03、07、08、09、11、12、13，沿用仓库忽略规则在本地保存规划和日志。手测指南随代码提交。

### 2026-12-03 指挥手沿用旧云台手的席位身份

按用户说明更新 P-007、项目约束及 T-009 的需求和验收。核对旧引擎中云台手的内部编号与空中机器人编号，以及本项目将机器人编号转为十进制字符串交给 MQTT 库的实现。后续指挥手连接按红 `6`、蓝 `106` 开发，图源和操作权限按 RM27 单独核对。本次为约定记录，无需启动程序；已核对文档引用，未进行 RM27 现场接入或权限验证。详见 [P-007](09_Open_Questions.md#2026-12-03-用户说明指挥手沿用云台手身份)。

### 2026-12-03 T-025 步兵工作台基地阵地控制变化

- **目标与依据**　S6 / REQ-025 / T-025 / AT-025 的第二段。固定通信 PDF 第 48 页表 2-1、第 58–59 页 §2.2.7；比赛规则第 29 页 §3.3.1、第 97 页 §5.6.2 表 5-20。服务器按变化向终端发布 `Event`，最高 QoS 1。第 1 字段为可选 int32 编号，第 2 字段为可选字符串，本段四个合法样本的参数均为单字符。两项不含单位、数组、序号或定时刷新要求。规则只允许基地原所属方完全控制该基地。复用 T-015 的步兵身份匹配、连接代次和明确局号。[固定本地资料核对](../../logs/t025-base-sources.json)
- **实现**　网页按所选基地列出两种合法选择。参数 1 在红、蓝基地分别表示红、蓝完全控制；参数 2 分别表示蓝、红临时控制。步兵工作台保留最近一次基地通知，交错触发前哨时可同时查看两行。静默保留，错参保留两条有效通知并显示诊断；换局、断线、停止和身份错配清理。沿用已有 Topic、两个字段和单次发送路径。复核中发现旧空中支援的两个手动动作和自动演示会误发 7、8，已修正这三处，保留演示本地状态。
- **手测**　在仓库根目录运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另开 PowerShell 运行 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页选红方基地阵地、蓝方临时控制并触发一次，Qt 基地行应显示“红方基地阵地 · 蓝方临时控制”。切换蓝方基地，两个可选状态随之改变。再触发前哨可检查两行并存，换局后两行应等待新通知。[四种选择、预期文字及停止方法](../../simulator/scripts/README.md#手测前哨与基地阵地控制变化t-025)
- **独立契约与状态（L1）**　工作区 Debug、Release 构建及各 13/13 项 CTest 通过。两版 `scripts/check-basic-data.ps1 -SkipBuild` 通过；四个基地、八个前哨组合分别与固定字节相符，覆盖错误类型、空串、缺参、截断、未知编号及身份与会话清理。[Debug CTest](../../logs/t025-base-debug-ctest.log) · [Release CTest](../../logs/t025-base-release-ctest.log) · [跨语言字节与生成物](../../logs/t025-base-release-wire.log)
- **模拟器与网页（L2）**　工作区模拟器专项及相关回归共 41 项通过。Broker 入站检查八组前哨、四组基地及一次重连后的新触发，每条 QoS 0、关闭保留；覆盖非法或缺失参数、错误局次、单次发送失败、自动及手动旧路径。真实 Edge 另测切换阵地、旧通用表单引导、MQTT 离线提示。正常模拟器脚本启停通过，红 3 的健康接口列出九种周期消息和单独的触发事件 5–8，临时端口已释放。[模拟器与回归](../../logs/t025-base-control-simulator.log) · [网页异常路径](../../logs/t025-base-control-web-offline.log) · [正常启停](../../logs/t025-base-launch.log)
- **真实 Qt 工作台（L3）**　运行 `.\simulator\.venv\Scripts\python.exe tests/check_outpost_event.py --configuration Release --browser`，在红 3 正常工作台交错观察八次真实 Edge 点击。Broker 收到八条预期字节，27 次窗口观察覆盖两类并存、消息非法、静默、换局、自动重连和手动停止重启。三次连接各订阅十个 Topic，步兵业务发布 0 次。首次自动化读取新窗口的控件树时遇到临时失效的句柄，已在只读快照处加有限重试，最终专项通过。客户端、网页和临时服务均已退出。[最终结果](../../logs/check-outpost-event-20261203-183108-162912/summary.json) · [逐步窗口读数](../../logs/check-outpost-event-20261203-183108-162912/window.jsonl) · [关闭记录](../../logs/check-outpost-event-20261203-183108-162912/closed.json)
- **现场、问题与剩余范围（L4）**　[P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 的官方步兵席授权、实际事件、机器人及真实阵地变化未验证；现场应将官方裁判记录逐条与工作台比对。沿用 [P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos) 的 QoS 上限。P-001、P-002、P-003 的收发名单及角色对应不在本次修改范围。另在旧主线复现带位置的自动赛事演示因 8/12 数量不同而启动失败，已登记普通实现问题，手动触发无需启动该演示。[基线复现](../../logs/t025-base-control-demo-baseline.log) · [问题记录](09_Open_Questions.md#已澄清的定义与普通实现问题)。REQ-025 仍有 12 种事件、完整历史容量及去重待实现，本轮需求统计仍为 7/36/37。

- **独立提交版本复验**　从前一版主线单独组合本轮 23 个文件。Release 构建、12/12 项 CTest、跨语言字节、模拟器 33 项及真实 Edge → MQTT → Qt 专项通过。[构建](../../logs/t025-base-clean-build.log) · [CTest](../../logs/t025-base-clean-ctest.log) · [独立字节](../../logs/t025-base-clean-wire.log) · [模拟器](../../logs/t025-base-clean-sim-final.log) · [真实窗口](../../logs/t025-base-clean-qt/summary.json)。完整 MQTT 回归两次均通过 19 个场景，各含 100 次启停。两次均记录一次 Broker 等待确认超时。第二次按消息追踪确认，红 3 在快速启停时有一条周期机制计时 `GlobalSpecialMechanism`（QoS 1）未在 5 秒内确认，随后的连接仍收到新数据。本轮阵地通知的逐条抓包与窗口核对通过。[完整回归](../../logs/t025-base-clean-mqtt/summary.json) · [重复回归](../../logs/t025-base-clean-mqtt-repeat/summary.json) · [超时所属消息](../../logs/t025-base-ack-trace.json)
- **交付与规划**　本地及 GitHub `main` 已同步到 `bdf76db`。原有 26 项未提交改动逐文件核对保留。规划 03、07、08、09、11、12、13 和运行日志按仓库约定在本地维护，程序、验收脚本及手测指南已随提交推送。下一段见页首的事件 4。[提交](https://github.com/zwz-2021/RM27_Client/commit/bdf76db8de94c669df0ddf3b33882b5a5c4bbfaf) · [Git 两端核对](../../logs/t025-base-git.json) · [原改动核对](../../logs/t025-base-isolation.json)

### 2026-12-03 核实官方学生版裁判引擎适用赛季

- T-074 / P-007。离线检查指定软件包的版本、默认 RMUC 场景和资源索引，沿入口核对比赛结算和科技核心装配方法，再对照本地两季规则 §5.8 以及固定 RM27 规则 §1.2。复核这些方法无需启动赛事服务；文件、行号和 PDF 页码见[资料审计](01_Source_Audit.md#2026-12-03-学生版裁判引擎的赛季)。
- 实际确认该包内置 RMUC 2026 学生版规则：正常到时结算先比基地剩余血量，装配区检测查找独立工程机器人。前者与 RM27 的累计控制度优先、后者与 RM27 的重装角色均可区分。P-007 已补充来源赛季，RM27 现场身份、图源和权限未验证。此次没有修改软件或推进其他开发任务。

### 2026-12-03 T-025 步兵工作台前哨阵地控制变化

- **范围和依据**　S6 / REQ-025 / T-025 / AT-025 首段。读取固定通信 PDF 第 48 页表 2-1 和第 58–59 页 §2.2.7，规则 §3.3.1（第 29 页）及 §5.6.2（第 97 页）。规则允许在授权信息范围展示比赛事件，阵地有临时和完全控制之分。复用 T-015 的匹配身份、连接代次和局号。两个事件不涉及 P-001 至 P-006 的特殊映射。
- **改动和可见结果**　模拟器网页可分别选择阵地和变更后的控制状态。5 表示红方前哨，6 表示蓝方前哨。两个编号共用四种控制状态。旧按钮和自动赛程中曾借用这两个编号表示旧赛季狙击，已移除此触发方式。步兵工作台显示本局最近一次收到的前哨通知。重复点击相同选择可再次触发。静默保留通知，换局、断线、停止或身份错配时清理；坏包和其他编号不会覆盖已确认的前哨变化。
- **启动及手测**　在仓库根目录启动 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另开终端启动 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页打开“前哨阵地控制变化”，选“红方前哨阵地”和“蓝方临时控制”，点“触发一次事件”。工作台应出现同一条通知，静默 4 秒仍在。换局后重新等待。[详细启动、测试及停止方法](../../simulator/scripts/README.md#手测前哨阵地控制变化t-025)
- **独立契约及状态（L1）**　按固定字段核对双向字节和两座阵地的 8 个合法组合，验证编号或参数缺失、空串、错值、截断、未知编号及长诊断。工作区 Debug、Release 各 13/13 CTest 通过，含事件原文与有限预览、重复触发、受损消息隔离、身份与局次清理。两版 `scripts/check-basic-data.ps1 -SkipBuild` 通过。[Debug CTest](../../logs/t025-debug-ctest.log) · [Release CTest](../../logs/t025-release-ctest.log) · [独立字节和生成物](../../logs/t025-wire-debug.log)
- **模拟器与服务（L2）**　专项 2 项及相关回归 33 项通过。专项在 Broker 入站独立核对两座阵地 × 四种状态的八组字节、QoS 0 及关闭保留。复核发现 Paho 可能在重连后重发已报失败的 QoS 1 通知。修正为单次尝试，并以本局首条比赛状态的 PUBACK 作为触发前提。真实 Paho 排队与断线重连用例验证失败点击不重放，同局后续周期发布仍可正常进行。旧通用网页表单把编号 5、6 引向专用卡片；Edge 实际验证了指引和 MQTT 离线反馈。[模拟器专项](../../logs/t025-simulator.log) · [基础及相关回归](../../logs/t025-base-simulator.log) · [网页异常路径](../../logs/t025-web-offline.log) · [正常启停](../../logs/t025-launch.log)
- **正常 Qt 客户端（L3）**　Release 以真实 Edge 点击四组选择，经本机服务、MQTT 到正常启动的 Qt 工作台。四次点击对应四条模拟器发布；静默、缺参、错值、截断、未知编号、换局、自动重连与手动重开均按预期显示。三次连接各精确订阅十类消息，步兵业务发布数为 0。接收配置及链路诊断快照也已实测。[Qt 与抓包汇总](../../logs/check-outpost-event-20261203-174156-381113/summary.json) · [逐步窗口读数](../../logs/check-outpost-event-20261203-174156-381113/window.jsonl) · [配置重开](../../logs/check-profile-20261203-173634-564761/summary.json) · [链路快照](../../logs/check-link-snapshot-20261203-173711-445068/summary.json)
- **工作区最终回归**　修复重放后 Debug 专项再次通过；完整 Debug MQTT 回归两次各 22 项通过，均含 100 次启停。临时 AMQTT 在两次压力运行中各记录一次等待 PUBACK 超时，上一轮 T-024 的日志也有同类记录。该日志未给出对应 Topic，不能归因于前哨通知。独立 Release 回归和本次网页到 Qt 专项均正常。[Debug 专项](../../logs/check-outpost-event-20261203-174832-851299/summary.json) · [完整回归](../../logs/check-mqtt-20261203-174709/summary.json) · [压力复测和 Broker 日志](../../logs/t025-mqtt-repeat.log)
- **独立提交复验**　以原 `main` 的 `3b4db7c` 加入本轮文件并单独生成 Python 绑定。Release 构建、12/12 CTest、跨语言字节、模拟器六组合计 32 项、Edge → MQTT → Qt 专项及含 100 次启停的完整 MQTT 回归（19 个场景）通过。[独立构建](../../logs/t025-clean-build.log) · [CTest](../../logs/t025-clean-ctest.log) · [字节](../../logs/t025-clean-basic.log) · [模拟器](../../logs/t025-clean-sim-final.log) · [Qt 专项](../../logs/t025-clean-evidence/check-outpost-event-20261203-174418-433084/summary.json) · [完整回归](../../logs/t025-clean-evidence/check-mqtt-20261203-174448/summary.json)
- **现场（L4）**　官方步兵席位授权、裁判系统实际事件和机器人现场均未验证。到场后需用获准的步兵席接入，同时对照裁判记录与客户端显示。涉及 [P-007 官方权限](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 和 [P-009 消息等级](09_Open_Questions.md#p-009mqtt-消息的实际-qos)。未新增协议疑问。下一步见页首的基地阵地事件。

- **交付**　客户端、模拟器、检查入口和手测指南已推送到 GitHub 主线。本地和远端 `main` 都为 `b80357a`，工作区原有的 26 项改动已逐路径核对保留。沿用仓库忽略规则，更新的规划 03、07、08、09、11、12、13 及本机日志留在当前工作区。已关闭本轮启用的临时服务和 Qt 窗口，移除独立复验目录。[提交](https://github.com/zwz-2021/RM27_Client/commit/b80357a808256e4dbce5cea1facfc1a1bfa796ab) · [本地与远端](../../logs/t025-git.json) · [工作区保留记录](../../logs/t025-isolation.json)

### 2026-12-03 T-024 步兵工作台全局特殊机制计时

- **范围与依据**　S6 / REQ-024 / T-024 / AT-024。复用已工作的 MQTT、静态身份匹配、单消息时效与 T-015 的会话和局次清理。固定通信 PDF 第 48 页表 2-1、第 57 页 §2.2.6 规定服务器向终端以 1 Hz 同步，最高 QoS 1。字段 1 为机制编号（repeated uint32），字段 2 为同序的秒数（repeated int32），无固定条数或固定包长。规则 §5.6.2、§5.6.4 提供比赛背景。[固定文件指纹与页文](../../logs/t024-sources.json)
- **实际改动**　共享定义、Python 生成物、C++ 编解码、精确订阅、会话与诊断接入第九条消息。模拟器按阵营保存完整样本。网页能编辑、清空并单独暂停或恢复发布。步兵工作台逐行显示报文原值。1、2 显示双方堡垒计时，3 至 6 固定指红前哨、蓝前哨、红基地、蓝基地，并分别解释正负方向与零。新消息替换整表，未知编号与重复项保留。坏包保留上次有效值及其原接收时间，3 秒无新数据后隐藏旧行。本机接收端在静态身份错配、换局、断线或停止时清理样本，同一机器人的复活保留全局计时。
- **启动与手测**　在仓库根目录先运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另开 PowerShell 运行 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页在红 3 视角按顺序填写编号 `4,1,6,3,2,5`、秒数 `-2,12,0,7,9,-1`。工作台第一行应为蓝方前哨阵地 −2 秒、对方推进，第三行为蓝方基地阵地 0 秒、激活状态无变化。清空两栏并保存后显示“当前无生效机制”。[完整手测步骤与预期六行](../../simulator/scripts/README.md#手测全局特殊机制计时t-024)
- **L1 独立契约及状态**　工作区 Debug、Release 均完成构建，各 13/13 CTest、两版 `scripts/check-basic-data.ps1 -SkipBuild` 通过。固定手写字节、packed/unpacked 对应、Python/C++ 双向检查、带符号边界、未知和重复编号、长度错误及会话清理见[字节检查](../../logs/t024-release-basic.log)、[Debug CTest](../../logs/t024-debug-ctest.log)、[Release CTest](../../logs/t024-release-ctest.log)。
- **L2 模拟器和网页**　机制专测及基础、受伤、复活回归合计 25 项通过，包含分阵营保存、换局清空、非法输入整条拒绝、独立暂停及恢复。正常模拟器脚本启动后声明九项 Topic，网页可打开，停止后临时端口已释放。复核发现成功回执先于下一次状态广播时，网页可能短暂显示错误的已存条数或发布状态。修复后用真实 Edge 控制回执顺序，复验保存、暂停、恢复、拒绝、草稿和迟到回执。[模拟器检查](../../logs/t024-simulator.log) · [启停检查](../../logs/t024-normal-simulator-launch.log) · [网页回执回归](../../logs/t024-mechanism-ack.log)
- **L3 真实 Qt 窗口**　Release 专项从真实 Edge 表单经本机模拟器和 MQTT，到正常启动的红 3 和蓝 103 Qt 客户端。相同六项样本在两个视角保持实体与顺序，红侧另验证源报文两列不等长、有效空包、停发过期与恢复、换局和停止重开。三次会话各精确订阅九项 QoS 1，步兵业务发布 0 次。首轮抓到的三个连续发布间隔为 1.008、1.007、1.005 秒。[抓包和窗口汇总](../../logs/check-mechanism-20261203-162141-527751/summary.json) · [Debug 专项](../../logs/check-mechanism-20261203-162456-677002/summary.json)。Debug 完整 MQTT 回归 22 个场景通过，含 100 轮启停、失焦、订阅故障、断线与重订阅，真实窗口的九项诊断快照也已复验。[MQTT 回归](../../logs/check-mqtt-20261203-162304/summary.json) · [诊断快照](../../logs/check-link-snapshot-20261203-162516-889718/summary.json)
- **L4 与问题记录**　官方席位授权、官方报文及真实阵地状态变化尚未验证，到场需在步兵席对照现场变化与收到的条目。沿用 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 的授权边界，[P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos) 已补本轮抓包。没有新增协议疑问。P-001 至 P-003 的名单和角色映射各按原任务维护。
- **最终版本复验**　网页修复后，工作区 Release 再经完整 Edge 表单和红蓝 Qt 窗口通过。另在干净主线组合本轮 45 个文件、重新生成绑定并完成 Release 构建，12/12 CTest、双向字节、22 项模拟器检查、网页回执、真实 Edge → MQTT → Qt 三次会话、完整 MQTT 回归 19 个场景通过。工作区多出的既有 CommonCommand、P-002 检查计入工作区各自的总数。复验后临时服务、客户端与端口均已释放。[最终工作区](../../logs/check-mechanism-20261203-162821-097875/summary.json) · [独立构建](../../logs/t024-candidate-final-build.log) · [CTest](../../logs/t024-candidate-final-ctest.log) · [字节](../../logs/t024-candidate-final-basic.log) · [模拟器](../../logs/t024-candidate-final-sim.log) · [Qt 专项](../../logs/t024-candidate-qt/summary.json) · [完整 MQTT](../../logs/t024-candidate-mqtt/summary.json)
- **规划**　同步 03、06、07、08、09、11、12 和本记录，保留历史审计状态。11 中的邮箱容量按实际代码复核为 68 份。下一轮进入 T-025 的前哨阵地控制变化通知，具体边界见本页“下一小步”。
- **交付**　程序、自动检查和手测指南已提交并推送到 GitHub `main`，两端均为 `3b4db7c`。原先 26 项未提交改动保留在工作区。本机规划和运行证据沿用仓库对 `docs/`、`logs/` 的忽略配置。[本轮提交](https://github.com/zwz-2021/RM27_Client/commit/3b4db7ce119c58a8a3beae1cd16810b9db55180b) · [两端核对](../../logs/t024-git.json) · [工作区隔离核对](../../logs/t024-isolation.json)

### 2026-12-03 T-023 步兵只读复活状态

- **目标与依赖**　S6 / REQ-023 / T-023 / AT-023。步兵只读席复用 MQTT 接收、T-015 匹配身份、按消息判断时效和会话清理。免费或付费的操作、扣费与实际结果分别留给获准席位的 T-031、T-032。REQ-023 当前为部分完成。
- **依据**　固定通信 PDF 第 48 页表 2-1、第 60 页 §2.2.9 定义服务器到终端、1 Hz、最高 QoS 1，三个可选布尔和三个可选 uint32。没有机器人 ID、数组或固定包长。第 60–61 页 §2.2.10 的静态字段 3 提供明确存活状态。规则 PDF 第 74–76 页 §5.3、95–96 页后勤规定解释读条与付费机制，推进速度随条件改变。本机显示报文原值，金币和资格由各字段分别决定。[核对的固定文件与页文](../../logs/t023-sources.json)
- **实际改动**　共享 schema、生成绑定、C++ 编解码、精确订阅、会话状态、诊断快照及 Qt 工作台接入。步兵看到待复活、当前 / 总读条、两种资格和所需金币；静态存活状态独立显示。模拟器按当前机器人保存整张表，支持未提供、显式 0 / 否和暂停发布。每次接收整份替换；身份错配、换局、观察到战亡后存活以及停止重开都会清除旧样本。该 Topic 静默 3 秒后过期；收到新的合法报文可恢复。
- **复现**　在根目录分别运行 `simulator/scripts/start.ps1 -CurrentRobotId 3` 和 `scripts/run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。网页选红 3 并发静态战亡，复活表单填进度 3 / 10、所需金币 42 后保存；再填 10 / 10，Qt 仍显示战亡。单独发静态存活后，旧复活数据清空。[完整启动及逐步手测](../../simulator/scripts/README.md#手测步兵复活状态t-023)
- **L1 独立契约与状态**　Debug 和 Release 各完成正常构建、完整 CTest 13/13、`scripts/check-basic-data.ps1 -SkipBuild`。独立固定字节、Python 与 C++ 双向编解码、六字段存在性、uint32 上界、截断、空包替换、身份和会话清理通过。[Debug CTest](../../logs/t023-debug-ctest.log) · [Release CTest](../../logs/t023-release-ctest.log) · [双向字节样本](../../logs/t023-release-basic.log)
- **L2 模拟器与网页**　复活 4 项、基础 13 项与受伤统计 4 项合计 21 项通过。覆盖只发送已保存的样本、布尔与 uint32 取值校验、非法输入拒绝、错机器人、旧网页表单、独立暂停恢复。共享 Python 生成物使用 protoc 29.3 复核，网页脚本通过语法检查。[模拟器独立检查](../../logs/t023-simulator.log)
- **正常启动入口**　另在独立提交树用临时端口和本机 AMQTT 运行模拟器 `start.ps1 -CurrentRobotId 3`、检查 HTTP 健康接口八项声明及网页复活表单，再由 `stop.ps1 -KeepBroker` 正常关闭，验证网页端口已释放。测试使用自建 Broker 并在结束时关闭。[启动和停止实测](../../logs/t023-normal-simulator-launch.log)
- **网页复核与修复**　切换机器人时旧回执曾使新表单继续显示忙碌，开关请求被拒时页面曾显示错误的勾选状态。现按连接、机器人和局次清理旧请求，失败时保留表单草稿、还原开关，允许重试。用真实 Edge 加可控的服务端回执复现并复验了两种错误及断线重连、旧回执、草稿刷新。[回执回归](../../logs/t023-respawn-form.log) · [完整网页示例](../../logs/t023-browser-card/web.png)
- **L3 正常 Qt 窗口**　Release 的真实 Edge 表单经临时模拟器、MQTT 和正常 Qt 入口完成闭环。完整样本 `08 01 10 0a 18 03 20 00 28 2a 30 01`，只保留否、零进度、零金币的样本 `08 00 18 00 28 00`。核对空包替换、坏包隔离、过期与恢复、读条达标且仍战亡、单独确认存活、错身份、换局、停止重开。两次步兵会话各订阅八项、业务发布均为 0。重复相同样本的 23 个间隔实测 1.002–1.041 秒。[抓包](../../logs/check-respawn-20261203-154727-264400/broker.json) · [18 项窗口观察](../../logs/check-respawn-20261203-154727-264400/window.jsonl)
- **客户端回归**　Debug 专项重新运行通过，18 项窗口观察、两次零业务发布。[Debug 专项](../../logs/check-respawn-20261203-155101-606287/summary.json)。初次在 Debug 链接完成前启动未能打开窗口，前述通过结果取自完整构建后的重跑。Debug 完整 MQTT 回归 22 个场景通过，含 100 轮启停、订阅拒绝、重连、错身份与零发布。[完整回归](../../logs/check-mqtt-20261203-155223/summary.json) 复用表单驱动的 T-022 Release 真网页检查和八项消息诊断快照通过。定位到测试浏览器仍在复活表单页面时直接退出，活动的 Socket.IO 连接偶发 Windows 连接重置，拖延模拟器关停。修复为先离开表单页，再关闭浏览器上下文与 Edge。保留原服务退出标准，三组双表单和完整 Release 闭环都干净退出。[最终 Release 专项](../../logs/check-respawn-20261203-155744-380983/summary.json) · [最终完整日志](../../logs/t023-close-window.log) · [受伤统计回归](../../logs/check-injury-20261203-155125-113639/summary.json) · [诊断快照](../../logs/check-link-snapshot-20261203-155150-824725/summary.json)
- **L4 与问题记录**　官方席位授权、机器人实机的资格、金币、读条以及静态状态到达时序仍未验证，需要官方裁判设备、相应席位和机器人同场核对。本轮涉及 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 和 [P-009](09_Open_Questions.md#p-009mqtt-消息的实际-qos)。未新增协议问题。P-001 至 P-003 的特殊映射、P-004 列明单位和 P-006 上行参数均未在本轮扩展。下一步为页首的 T-024。
- **独立提交复验**　从原主线组合本轮 45 个文件并重新生成绑定。仅含本轮改动的 Release 完成构建、12/12 CTest、双向编解码及模拟器 18 项回归。工作区另有原先的 CommonCommand 检查和弹量回归，两套测试计数各依其实际源码。最终候选构建再经真实 Edge 表单、MQTT 与 Qt 窗口验收，进程和临时端口已释放。[独立构建](../../logs/t023-candidate-build.log) · [CTest](../../logs/t023-candidate-ctest.log) · [模拟器](../../logs/t023-candidate-sim.log) · [Qt 汇总](../../logs/t023-candidate-qt/summary.json) · [最终窗口记录](../../logs/t023-candidate-qt/window.jsonl)
- **规划与提交**　更新 03、06、07、08、09、11、12、13。02 的需求边界和 02、07、08 的历史审计状态保留。手测说明、程序和检查已提交，本地与 GitHub 的 `main` 对应 `a17f201`。开工前的 26 项未提交文件仍在原工作区。依仓库已有忽略规则，planning 和运行证据保存在本机。[本次提交](https://github.com/zwz-2021/RM27_Client/commit/a17f20109622dd6a796f7efac2c10472ab7ef49e) · [两端核对](../../logs/t023-git.json)

### 2026-12-02 T-022 一次存活受伤统计

- **范围**　S6 / REQ-022 / T-022 / AT-022。复用 S2 接收接口及 T-015 的会话、身份和局次清理，步兵工作台只读显示本次存活的十项统计。REQ-015、006/007/010/011、模拟器与现场任务的整体状态按各自完整范围判断。
- **依据**　固定通信 PDF 第 48 页表 2-1、第 59 页 §2.2.8 规定服务器到终端、1 Hz、最高 QoS 1，十个独立可选 uint32。第 53 页局次与第 60 页静态存活状态提供可观察的清理边界。对照规则 PDF 第 67–69、73–74 页，显示值取自服务器；此消息没有机器人 ID、局号、生命编号或固定字节长度。[本地依据与指纹](../../logs/t022-sources.json)
- **程序与网页**　共享 schema、Python 生成物、C++ codec、精确订阅、状态、诊断快照和 Qt 工作台接通。总量与分类分别取报文原值。新消息整份替换，缺失项显示横杠，击杀者零显示“未检测到（0）”。模拟器保存当前机器人的表单后周期发布，初始未保存不发，显式保存空表会发空报文。静态身份、局次及统计按到达顺序处理，换局、观察到复活、身份失配和会话结束都会清除旧统计。暂停该 Topic 达到本机 3 秒阈值后提示过期，收到新样本后恢复。
- **复现**　在仓库根运行 `simulator/scripts/start.ps1 -CurrentRobotId 3`，另一窗口运行 `scripts/run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。检查时 8000 端口仍运行旧版模拟器，3333 端口已有 Broker。手测前先用 `simulator/scripts/stop.ps1 -KeepBroker` 停止旧后端，再运行上述启动命令。默认服务在开发验证期间保持运行。把累计受伤填 36、击杀者填 0，保存后应看到 36 和未检测到。只填 7 再保存，其余项目应变为缺失。复活和换局后等待新报文。[完整手测步骤](../../simulator/scripts/README.md#手测一次存活受伤统计t-022)
- **L1 独立契约与状态**　Debug / Release 都运行了 `scripts/build.ps1`、完整 CTest（各 13/13）和 `scripts/check-basic-data.ps1 -SkipBuild`。固定字节、独立的 Python/C++ 样本、uint32 边界、空包、零、坏包及重生/换局/会话清理通过。固定版本 protoc 再生成无漂移。[Debug CTest](../../logs/t022-debug-ctest-final.log) · [Release CTest](../../logs/t022-release-ctest-final.log) · [独立字节与双向样本](../../build/t022-basic-release.log)
- **L2 模拟器与网页**　`python -m simulator.tools.check_injury_stat` 4/4，基础回归 13/13，模块回归 8/8。Edge 实际填表，总量 91、17mm 分类 3、击杀者 0 对应 QoS 1 负载 `08 5b 18 03 50 00`；改成只填总量 23，对应 `08 17`。越界值保持前次数据。复核时修复了战亡 → 未知 → 存活后仍重发上一条生命的模拟器错误。[专项结果](../../logs/t022-sim-injury.log) · [真实网页与抓包](../../logs/t022-injury-web.log)
- **L3 正常客户端**　`tests/check_robot_injury.py --configuration Debug` 与 Release 的 `--browser` 均通过。Release 从真实 Edge 表单进入临时模拟器和 AMQTT，再经正常 `scripts/run.ps1` 入口到可见 Qt 标签。核对十项值、空包、零、越界、坏包、过期/恢复、非零击杀者、复活、换局、错身份与停止重开。四个相邻同样本实测间隔为 1.017、1.006、1.014 秒；两次步兵会话各精确订阅七个 Topic，业务发布均为 0。测试关闭自建的服务和窗口。[Debug](../../logs/check-injury-20261202-230717-434794/summary.json) · [Release 浏览器闭环](../../logs/check-injury-20261202-230742-900450/summary.json) · [Qt 窗口观察](../../logs/check-injury-20261202-230742-900450/window.jsonl) · [网页截图](../../logs/check-injury-20261202-230742-900450/web.png)
- **回归与修复**　11 月的焦点测试有时把 W 抬键送回产品窗口。测试探针现分别记录两个窗口的按键，副窗获得焦点后才发送抬键。Debug 完整 `scripts/check-mqtt-receive.ps1 -SkipBuild` 通过 22 个场景，包括焦点转移、红蓝身份、100 次启停、坏包及掉线自动重订阅。Release 诊断快照回归通过。修正个人配置测试中残留的五条订阅预期后，红 3 保存蓝 103 并重开通过，四次连接均精确订阅七条，业务发布均为零。[个人配置复验](../../logs/check-profile-20261202-230917-629975/summary.json)首次在 Debug 链接过程中启动检查遇到 Windows 文件占用；在链接完成后完整重跑通过。[完整 MQTT 回归](../../logs/check-mqtt-20261202-230517/summary.json) · [诊断快照回归](../../logs/t022-release-snapshot.log)
- **L4 与问题**　官方 RM27 接入授权、机器人和裁判服务器现场的报文及时序未验证。无法观察到的复活不推算，模拟器结果只覆盖已观察的转换。沿用 [P-007 官方身份](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 和 [P-009 QoS](09_Open_Questions.md#p-009mqtt-消息的实际-qos)；未新增协议疑问。回归保持原 P-002 工作树已有的四项弹量。P-001、P-003 的迁移范围未扩展，下一项见页首。
- **独立提交复验**　以远端原有版本为起点，排除工作区已有的 P-002、P-006 等改动，仅组合本轮 44 个文件。在该干净候选树重新生成 Python 绑定、构建 Release，12/12 CTest、固定字节互操作、模拟器专项 4/4 和 18 项真实 Qt 窗口观察均通过。两次会话零业务发布。工作树的 13 项 CTest 还包含此前未提交的 CommonCommand 检查，所以两组总数不同。[候选构建](../../logs/t022-candidate-20261202/build.log) · [候选 CTest](../../logs/t022-candidate-20261202/ctest.log) · [候选 Qt 闭环](../../logs/t022-candidate-20261202/qt/summary.json)
- **规划和交付**　更新 03、06、07、08、09、11、12 和 13。02 的需求边界及既有带日期的审计列保留。本地与 GitHub 的 `main` 已核对同为 `5bed992`，提交了本轮代码、检查和手测指南。原有 26 项未提交文件留在工作区；规划和运行证据遵循仓库现有忽略规则保存在本机。[本次提交](https://github.com/zwz-2021/RM27_Client/commit/5bed992228b5fbfb53ff39ee9a533269fde109ac) · [两端核对](../../logs/t022-git.json)

### 2026-12-02 反查旧引擎的云台手登录与地图分发

- T-074 / P-007。为确定旧云台手是否真的使用此前在面板发现的 46/56，离线核对官方包中 `AdapterSvrS0.exe`、`RMServer.exe` 的方法体，调用原有资源读取函数查看 `DataFile.dat` 中的正常登录、地图和雷达显示脚本。复核时按 2026 → 2025 → 2024 场景入口追到实际方法，再检查本季及学生版覆盖项。无需启动服务器。
- 旧选手端登录按红蓝分别识别 46/56，比赛脚本在地图标记分支将这两个来源明确称为云台手，并把转发结果回给原发送者。房间创建操作端与查找对应机器人是两个步骤，旧雷达标记快照按队发给客户端。方法、脚本行号和编号对应关系见 [P-007 代码核对](09_Open_Questions.md#2026-12-02-从服务器代码追踪旧云台手的连接身份)。
- RM27 无空中、飞镖时能否沿用空中身份，及 MQTT 是否取红 6、蓝 106，仍需 RM27 配置或现场证据。未实施客户端配置变更，未验证现场身份或图源。

### 2026-12-02 从官方学生版引擎包核对指挥席连接

- 本轮为 T-074 / P-007 资料核查，目的是确定指挥手自定义终端的接线、服务器地址，以及空中和飞镖均未上场时的登录编号。只读检查指定软件包的联网手册、服务器场景、设备编号和客户端编号处理，并与固定 RM27 规则、通信协议及本项目 MQTT 连接代码对照。复核无需启动程序，包内文件和页码见 [P-007 本次记录](09_Open_Questions.md#2026-12-02-核对官方学生版赛事引擎包)。
- 确认包内 `192.168.1.2` 属于裁判端电脑，RM27 自定义终端从操作间 RJ45 接入，本机 `192.168.12.2`，MQTT 服务器 `192.168.12.1:3333`。引擎默认场景为 2026 对抗赛，已查资料没有给出 RM27 指挥席专用的 MQTT 登录编号。红蓝席位的实际身份、图源和权限继续记在 P-007，本次未接入官方设备或运行赛事服务器。

### 2026-12-02 清理自定义客户端范围外的问题记录

按用户要求删除雷达串口问题及其在现行规划中的引用。复核[问题总览](09_Open_Questions.md#问题总览)和详情，均保留八项，编号为 P-001 至 P-007、P-009。本次仅调整文档，无需启动程序。

### 2026-12-02 P-009 明确实际 MQTT 收发的 QoS 依据

- 按用户说明更新 [P-009 问题记录](09_Open_Questions.md#p-009mqtt-消息的实际-qos)，将协议解释标为已解决。复核固定通信协议表 2-1（PDF 第 47–51 页），32 种消息的最高 QoS 均为 1。附录三（第 83–84 页）的 QoS 2 是两个示例发送函数的默认参数，仅用于举例。
- 本轮为 T-074 文档维护，无需启动程序。已核对问题总览、用户说明索引与详情的结论和链接。既有本地接收检查覆盖六类消息，其余消息及上行发送按对应任务验证，RM27 官方设备仍未验证。

### 2026-12-02 P-007 指挥席接入疑问说明

- 按 T-074 核对固定规则表 3-1、3-2、§3.3.1、§5.7.2 和通信第 2 章、§1.3.1、§2.2.1、§2.2.13。指挥手可配置终端、干预哨兵，位置消息中的 7/107 表示坐标属于哨兵。连接时应填写所连机器人的编号；这些条款没有给出指挥席在空中、飞镖系统均未上场时应填的编号。
- 此次为原文核对，无需启动程序。指挥席实际连接身份、可收图源、旧称“云台手”对应的地图发送权限，以及多席接入和更换控制来源后的实际收发，仍见 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)。本次未进行现场验证。

### 2026-12-02 P-005 确定沿用 RM26 的图传处理方式

- **本次决定**　按用户说明，默认上游完成降画质、断流等图传效果。客户端显示收到的画面，无新帧时提示画面过期或无视频，收到可解码的新帧后恢复更新。判罚与热量保留提示。重复通知、限制同时发生或重连时，不从旧通知重新计时。详见 [P-005 执行方案](09_Open_Questions.md#2026-12-02-用户指定的图传处理方案)。
- **查看与检查**　本次为文档调整，无需启动程序。已核对项目约束、问题总览、REQ-028、T-028 与 AT-028 的处理分工、未实施及未验证状态，并同步路线和资料中引用该方案的说明。
- **尚待验证**　黄牌对本地地图和自定义 UI 的覆盖、重连后能否确定剩余判罚、官方现场的实收画面仍按 P-005 核对。T-027、T-028 留在原任务阶段，未修改程序或原始 PDF。

### 2026-12-02 P-005 核查 RM26 独立裁判模拟器

- **范围与结果**　核对旧网页、状态更新、MQTT 发布和主视频发送，补入 [P-005 模拟器实测](09_Open_Questions.md#2026-12-02-rm26-裁判模拟器实测)。红、蓝单机黄牌按钮和双方黄牌按钮使用的编号与内部扣血分支未对齐，蓝方单机与顶部双方按钮可发出完全相同的字节。所有判罚共用的 10 秒是模拟器默认值。卡片热量与协议动态热量独立，自动过热警告会排队，之后可以集中发出；无可供重连恢复的有效限制清单。
- **复现入口与实测**　在同级 RM26 工程的 `sim` 目录启动 `python -m server.main --target-ip 127.0.0.2 --web-host 127.0.0.1 --mqtt-host 127.0.0.1 --mqtt-port <本机测试Broker端口> --web-port <空闲端口> --current-robot-id 3`。本次使用独立的本机 AMQTT、两个 MQTT 订阅者、网页所用 Socket.IO 接口及主图传 UDP 3334，兼容数据 UDP 关闭。依次触发红 3、蓝 103、顶部双方黄牌并对照血量与报文；让一名订阅者错过一次黄牌后以原 ID 重新订阅。卡片超热后观察冷却，再用协议动态输入单独发送 0.5。播放本地样片，分别在黄牌、保持热量 300、基地失血与飞镖事件后检查新帧的分片是否收齐。原始报文、血量差、重连观察及完整帧号均见[本机结果](../../logs/p005-rm26-simulator-20261202/loopback.json)。
- **边界与状态**　验证的是 RM26 模拟器发送端的行为。本次没有测量图像清晰度、启动 Qt 或使用官方设备；现场各席报文、遮挡位置、重连剩余时间和 RM27 画质执行位置仍未验证。未修改两季程序，T-027/T-028 保持原状态。

### 2026-12-02 P-005 两季规则与 RM26 提示行为对照

- **范围与结果**　核对用户指定的 RM26 规则 V2.2.0、固定 RM27 规则 V1.0.0 与 RM27 通信协议，更新 [P-005 两季对照](09_Open_Questions.md#2026-12-02-两季比赛规则对照和剩余缺口)。两季一般过热均要求热量回零，旧提示可能在回到上限时就消失。两季正文与图 5-1 对严重阈值等号的写法有别，严重分支只明确当局发射机构锁定。黄牌及飞镖的画面范围大体沿用，记录黄牌转红门槛变化。基地失血导致画质下降是 RM27 新增机制，纠正上条仅凭 RM26 播放器推断官方已处理的说法。
- **查看与实际检查**　无需启动程序。按问题记录中的 PDF 页码逐项复核正文、流程图、表格和脚注；检索两季规则全文，复读 RM26 的热量取整、解除提示、判罚计数代码，并核对 RM27 基础解码保留热量小数及字段存在性。预期区分规则规定的恢复条件、旧客户端的提示和实际图传变化；结果及尚不能还原的重连情形见问题记录。
- **未验证**　未进行客户端或设备测试。现场收流、各席的黄牌通知、画面遮挡和新赛季画质处理位置仍需同场核对。本轮为资料对照，T-027/T-028 未实施，无新增问题编号。
- **后续答疑汇总**　对照 P-005 和任务表，归纳了各类限制的已知处理办法。重连后若缺少触发历史，单个低于上限的正热量值不能还原过热状态，黄牌累计数也不能还原遮挡剩余时间。本次仅汇总既有结论，无需启动程序。

### 2026-12-02 P-005 按 RM26 的做法推断 RM27 的处理边界

- **范围与结果**　结合 RM26 收流、过热提示、黄牌计数和重订阅行为，补入 [P-005 开发推断](09_Open_Questions.md#2026-12-02-依据-rm26-做法对当前开发的推断)。一般过热要区分热量回零与实收新帧，后勤降质优先考虑在上游完成，黄牌则须单独核对官方显示链能否覆盖本机绘制的地图和 UI。真实连续黄牌的时长应累加，重投及重连不能用旧通知重开计时。
- **复查方式与边界**　无需启动程序。对照固定比赛规则 PDF67–68、95–96、125 和通信协议 PDF58–59、65–66，核对规则的恢复条件及判罚消息实际提供的字段，并对照上条 RM26 源码核查。规则能说明应有的画面效果，现有报文不能独立还原每次黄牌的起止。本轮更新问题与进度记录，未实施 T-027/T-028，也未开展现场或产品测试。P-005 的执行分工及重连恢复仍待确认。

### 2026-12-01 P-004 明确单位并精简记录

- **改动**　按用户说明将 [P-004](09_Open_Questions.md#p-004mqtt部分坐标与时间单位基准未明确) 合并为消息拆分背景、单位表和执行边界，替代重复的缺口分析；同步项目约束及相关需求、协议、任务、验收中的现行单位要求。保留历史实测，不将文档决定写成程序完成。
- **依据与检查**　核对本地 2026 通信 PDF2 的 V1.3.1 修改日志，确认旧 `MapClickInfoNotify` 拆分背景；逐项核对用户指定的 m/dm/s、二维地图暂不用 z、路径相对起点及三端一致要求，检查本地链接和其他问题内容保留。无需启动程序，未运行产品测试或修改原始 PDF。
- **状态**　单位处理办法已明确；程序适配、坐标变换和现场验证按对应任务继续。旧答疑中的单位待确认结论由本次说明替代，历史运行结果仍保留原范围。

### 2026-12-01 RM26 对黄牌、过热和后勤画质的处理答疑

- **范围与改动**　核查 RM26 客户端版本 `e291f2f`，在 [P-005 问题记录](09_Open_Questions.md#2026-12-01-rm26-客户端对黄牌过热和后勤画质的实际处理) 补入三种限制各自的收包、显示和重连行为，关联 T-027、T-028。本轮只做源码答疑和文档记录。
- **复查方式与结果**　无需启动程序。在同级 RM26 工程运行 `rg -n "updateRefereeWarning|checkHeatLimit|updateGlobalLogisticsStatus|showRefereeWarning|isVideoConnected|setSignalQuality|subscribeToTopics" src`，沿消息定义、接收处理、视频控件和提示控件逐段核对。预期区分收到判罚、提示仍可见、图传仍有新帧三件事。实际查到普通黄牌累计数采用报文值，警告每次覆盖并重新等 3 秒后淡出；过热文字由热量触发；后勤数据未驱动播放器降质；重连重新订阅，未见补取当前有效限制的步骤。
- **待确认项**　RM26 通信沿用已确认的赛场基准。本次未进行设备对照或启动客户端，无法判断官方上游对各限制的实际处理，也无法据旧源码确定 RM27 限制的权威起止和并发、重连行为。P-005 仍待确认，无新增问题编号。

### 2026-12-01 RM26 地图标记消息实际处理答疑

- **范围与改动**　按用户追问核对 RM26 客户端实际怎样使用 `MapClickCmd/MapClickInfo`，属于 T-074 源码答疑，关联 T-042/043 和 [P-004](09_Open_Questions.md#p-004mqtt部分坐标与时间单位基准未明确)。补充旧界面入口、本地显示、上行构造、订阅与接收边界；没有修改程序或推进实现任务。
- **实际结论**　旧上行类型和 Topic 均为 `MapClickInfoNotify`，没有直接使用两个正式同名消息。普通操作页 M→A/B/I→点击，先画本地标记再在 MQTT 连接时尝试上行；米制坐标、七字节目标列表、RADAR 分支、旧 mode/type 编码、QoS 1 和两层间隔分别记录。两套 MQTT 接收链没有 `MapClickInfo` 专用订阅和消费，旧 `kMapClick` 分支为空；不能把本地图标或发出信号当作接收同步或发送成功。
- **查看与实际检查**　无需启动程序。用 `rg` 检索旧 `src/tests` 的消息名、`sendMapClickInfo` 和 `mapClicked`，逐段读取 MainWindow、MiniMap.qml、NetworkManager、MqttClient、GameData 及 proto；并行独立核对界面入口与网络链。预期区分“操作产生本地标记”“尝试上行”“收到服务器同步”，源码支持记录中的边界。新增文档本地链接与关键引用已静态核对；未运行 Qt、Broker、模拟器或产品测试。
- **未完成与后续**　没有新增问题编号或质疑旧通信既有验证。P-004 的下行单位与实体坐标基准仍保留，RM27 收发实现及现场验证未由本次答疑代签；其他任务状态和当前下一小步保持。

### 2026-12-01 MapClickInfo 与 MapClickCmd 区别答疑

- **范围与结论**　T-074 只读协议答疑，关联 T-042/043 与 [P-004](09_Open_Questions.md#p-004mqtt部分坐标与时间单位基准未明确)。固定 2027 通信 PDF49 的概览明确 `MapClickCmd` 为终端→服务器的地图标记指令，`MapClickInfo` 为服务器→终端的地图标记信息同步；PDF67–68 的八个字段编号、类型和内容相同，消息名称和方向不同。Info 没有成功/失败或机器人执行状态字段，不能据此认定 Cmd 已执行成功。
- **核对与查看方式**　无需启动程序。复读开发入口、路线、当前进度、问题与任务表，读取固定 PDF49/67/68，渲染并目视 PDF49 的方向表；对照 [协议矩阵](03_Protocol_Coverage.md#17-mapclickinfo) 与旧 `NetworkManager.cpp:681–705`，确认旧上行实际名为 `MapClickInfoNotify`。预期能区分发标记、收标记和执行结果；实际原文与源码支持该区别。
- **改动与边界**　仅补本条进度记录，没有修改程序或原始 PDF，没有启动客户端、模拟器或运行产品测试。没有新增协议问题；P-004 的地图单位与实体基准缺口保持已有记录，未把字段结构相同写成单位问题已解决，未推进实现或现场验收。

### 2026-11-29 P-006 按 RM26 客户端迁移 CommonCommand 参数

- **范围与依据：** 用户明确两季本消息内容一致，要求采用 RM26 客户端处理并关闭 P-006。读取旧 `NetworkManager`、`CommonCommand` 定义、普通补给/复活/远程兑换面板及 `MainWindow` 调用链；核对固定两季通信 §2.2.25，目视 2027 PDF72，保留[来源文件指纹](../../logs/p006-migration-20261129/sources.json)。本轮为 REQ/T/AT-006/007/063 的参数契约切片及 T-074 记录维护，涉及 T-030..035，但不提前交付完整赛事业务。
- **实际参数：** cmd1/2 直接写发数；RM27 普通兑换按 17mm 正10倍数、42mm 最小1发校验，不继承旧界面100/10的步长限制。cmd3/4沿用旧实值0，不按ID或阵营推导。cmd5沿用旧面板构造的17mm100发、42mm10发；旧界面后续策略拦截该命令的事实单独记入P-006，不写成已成功发布。cmd6为整数百分比，沿用1..100校验和默认60。费用、资格及实际到账效果由后续业务实现。
- **客户端程序：** 新增 `CommonCommandCodec`，直接编码字段1/2，提供具名请求入口、非法数值拒绝及独立解析。共享 `rm27_base.proto` 按原文使用 optional uint32，并由固定 protoc 29.3 重新生成 Python 模块。零参数发送时省略第2字段，与RM26字节相同；解析仅对cmd3/4接受缺失param代表0，同时保留缺失/显式0区别。该消息独立于六类接收消息，不加入接收订阅或快照。10Hz、QoS1和100ms仅为契约元数据，本轮没有新增业务网络发布或运行中的限频器。
- **模拟器：** MQTT回调和SocketIO `common_command` 共用参数验证，负数、越界、错误类型、缺失及不支持的构造值均拒绝。发数/百分比不再经过索引或ID猜测。cmd1/2/5/6明确记录或返回业务未实现；cmd3/4保留旧索引0复活工具，仅验证其参数接入，不将旧费用/血量效果列为RM27验收通过。网页没有独立CommonCommand参数编辑器，本轮不新增网页操作；已有SocketIO入口随共享规则更新。
- **启动与预期：** 根目录运行 `./scripts/build.ps1 -Configuration Debug` 或 `Release`。将本机Qt和编译器的bin目录加入当前进程PATH后，运行 `ctest --test-dir build/local-debug --output-on-failure`（Release对应local-release）；参数交叉检查为 `./simulator/.venv/Scripts/python.exe -X utf8 tests/check_common_command.py --client-check <对应构建目录/bin/RM27_CommonCommandCheck.exe的绝对路径>`；模拟器检查为 `./simulator/.venv/Scripts/python.exe -X utf8 -m simulator.tools.check_common_command`。预期固定字节与旧标量定义一致、共享optional定义保留存在性、两个入口拒绝相同非法参数，且不产生未实现兑换的状态修改。
- **实际检查：** Debug/Release构建成功，两版各13项CTest全部通过；两版各14组固定字节、旧scalar格式兼容与Python/C++双向检查通过，包含普通兑换10/1发、多字节原值、uint32边界、复活缺失/显式0。模拟器5项检查通过，覆盖真实处理函数、非法输入无状态修改、未实现业务不报成功，以及当前机器人非首项时仍保留旧参数0。共享生成漂移检查通过；独立复核未发现与旧源码或问题结论不符之处。完整证据见下方，原有P-003检查只回归其历史范围，不代表补齐其待实施项。
- **检查证据：** [Debug构建](../../logs/p006-migration-20261129/build-debug.log)、[Release构建](../../logs/p006-migration-20261129/build-release.log)、[Debug CTest](../../logs/p006-migration-20261129/ctest-debug.log)、[Release CTest](../../logs/p006-migration-20261129/ctest-release.log)、[Debug互操作](../../logs/p006-migration-20261129/interop-debug.log)、[Release互操作](../../logs/p006-migration-20261129/interop-release.log)、[模拟器5项](../../logs/p006-migration-20261129/simulator.log)、[生成漂移](../../logs/p006-migration-20261129/schema-check.log)。
- **问题与边界：** [P-006](09_Open_Questions.md#p-006commoncommand部分param业务编码缺失)标为已解决，同步AGENTS、需求、协议矩阵、路线、任务和验收；没有新增协议问题。未进行新的真实MQTT发布时序、Qt兑换界面、官方设备或机器人现场验证，不将编码成功当成交易成功。完整REQ-030..034及其他阶段仍按原计划推进；原PDF、RM26项目、用户已有工作区修改保持，未提前实施T-022。docs目录沿用仓库原有忽略规则，文档已写入本地，未修改忽略配置。

### 2026-11-25 P-004 从 RM26 客户端查找坐标和时间单位

- **范围与改动**　按用户要求先读取 RM26 客户端，属于 T-074 源码答疑与记录，关联 P-004 及 REQ/T/AT-020/026/040/041/042/043/045/046/047。更新 [P-004](09_Open_Questions.md#p-004mqtt部分坐标与时间单位基准未明确) 的当前结论、总览和逐字段证据；本轮没有修改产品代码、原始 PDF、需求状态或推进其他阶段。接受此前已确认的 RM26 通信基准。
- **查到的单位**　`RobotPosition.x/y`、旧地图点击上行 `MapClickInfoNotify.map_x/map_y` 按米；路径 `offset_x/y` 按分米，起点也为分米；`Buff.buff_max_time/buff_left_time`、科技核心 `remain_time_all`、动态状态 `out_of_combat_countdown` 按秒。逐项证据来自字段注释、实际保存及界面换算/秒数显示，没有以模拟器默认值代替客户端证据。
- **仍缺的依据**　Z 仅解析和记录，未参与位置使用；旧客户端没有 `MapClickInfo` 同名下行消费链；`remain_time_step` 仅保存并暴露属性，没有后续显示或计时。这三项仍无直接单位依据。小地图、路径图层与战术地图的画布方向分别记录，实体场地原点和 Z 高度零点未查明。旧显示兼容 0～1 与路径逐项累计不改变固定 2027 MQTT 的相对起点定义；本轮未扩展为修复旧界面的任务。
- **查看方式与预期**　无需启动程序。在项目根目录用 `rg -n 'RobotPosition|MapClick|offset_x|buff_max_time|buff_left_time|remain_time_all|remain_time_step|out_of_combat_countdown' ../RM26_Client/src -g '!*.pb.*'` 定位，再沿 GameData、MainWindow 和 QML 使用处核对。当时逐项区分旧源码已查明与未查明的单位；现行执行依据见 P-004 的 2026-12-01 用户说明。
- **实际检查**　并行只读追踪坐标、路径、时间三条消费链，独立复核时间表；读取本地 2026 通信 PDF59–68、固定 2027 通信 PDF62–68/70，渲染并目视固定 2027 PDF66 的路径表。保存[原文及指纹](../../logs/p004-client-analysis-20261125/official-sources.json)、[12 个客户端文件的摘录及指纹](../../logs/p004-client-analysis-20261125/client-source-evidence.json)；完成新增文档本地链接、表格及来源指纹静态检查。写入时重新读取并保留同期新增的 P-002 完成记录与 P-003 说明。
- **实施与验证边界**　没有启动 Qt、模拟器或 Broker，没有运行产品测试；本次是客户端源码结论，不是 RM27 功能迁移或现场验证。P-004 部分单位已有可追溯依据，其余缺口保留；未新增问题编号，后续仍按用户选定的小任务实施。

### 2026-11-25 P-002 己方四项弹量迁移完成

- **范围与依据**　按用户本轮要求完成 P-002 相关已有实现，关联 REQ/T/AT-017、006、007、063 及模拟器 T-062。复读固定通信 PDF55–56 第12字段 `repeated int32`、PDF48 的1Hz/最高QoS1，以及指定 `../RM26_Client/sim/server/mqtt_publisher.py` 实际发布/名册和 `src/core/GameData.cpp::updateGlobalUnitStatus` 按名单接收。沿用可靠旧基准的顺序对应逻辑，仅将本消息己方名单适配为红 `[1,3,4,7]`、蓝 `[101,103,104,107]`；[原文与源码指纹](../../logs/p002-migration-20261125/sources.json)供追溯。旧项目和原始 PDF 未修改。
- **程序改动**　`BasicData` 四项名册、`BasicCodec` 空或四项校验及 `ClientViewModel` 归属文案同步。模拟器实际发布复用四项名册，从完整内部状态按 ID 取值，缺值补0，排除旧2/6及敌方弹量；网页三个相关输入位置只给名单内机器人编辑。保留第12字段int32、零/负值、八项血量、十二台共享内部状态和独立动态弹量。P-001、P-003、其他消息及阶段未实施。C++、双向字节、模拟器、MQTT、配置保存夹具和冒烟检查同步更新。
- **启动与预期**　先运行 `scripts/build.ps1 -Configuration Debug`（Release同理）；离线用 `scripts/check-basic-data.ps1 -Configuration Debug -SkipBuild`，真实链路专项用 `scripts/check-mqtt-receive.ps1 -Configuration Debug -SkipBuild -P002Only`（两项均可换Release）。手测用既有模拟器及客户端启动入口、匹配当前机器人ID，在网页基础表给四台己方机器人填不同弹量并离开输入框，Qt全队状态应按对应ID显示；切红蓝后只显示新己方四项，自身动态允许量独立。
- **构建与离线实际结果**　Debug/Release 构建成功，各12项CTest全部通过；两版 `check-basic-data.ps1` 通过（C++固定字节、Python↔C++全字段/边界、模拟器13项）；模拟器HTTP/WebSocket/MQTT冒烟检查及JS语法检查通过。新断言覆盖按ID重排和旧槽干扰、缺值仍四项、空数组、int32上下界、错误长度和动态独立。日志见 [Debug构建](../../logs/p002-migration-20261125/build-debug.log)、[Release构建](../../logs/p002-migration-20261125/build-release.log)、[Debug CTest](../../logs/p002-migration-20261125/ctest-debug.log)、[Release CTest](../../logs/p002-migration-20261125/ctest-release.log)、[Debug离线](../../logs/p002-migration-20261125/basic-debug.log)、[Release离线](../../logs/p002-migration-20261125/basic-release.log)。旧P-003测试仅作既有范围回归，不证明其同日新要求已完成。
- **Qt实际网络结果**　[Debug专项8项](../../logs/check-mqtt-20261125-224818/summary.json)、[Release专项8项](../../logs/check-mqtt-20261125-224853/summary.json)均通过。正常网页同用接口输入红 `[11,-7,0,2147483647]`、蓝 `[-2147483648,-17,0,1077]`，逐项核对实际MQTT、Qt数组和带ID文案；再单独改4/104弹量，动态允许量999保持。独立手写字节在红3和蓝103均验证极值、零、负值、空数组清旧及错误长度1/2/3/5/6/7/8/12整包拒绝，正确报文可恢复。八项血量保持，两接收身份均零业务发布；服务、线程和临时端口已回收。对应目录含原始报文、Qt JSONL和QML截图。
- **真实网页检查**　隔离端口启动正常模拟器，在浏览器用真实键盘输入红 `[11,-33,0,77]`、蓝 `[-101,1033,0,1077]`，失焦提交并刷新确认保留，切蓝103再红3。Broker共截获180包，均八项血量、四项弹量、QoS1；对应红31包/蓝10包的发布周期中位约1.007秒。十二台共享状态按ID保留，两临时端口及进程正常关闭。[网页与报文汇总](../../logs/p002-migration-20261125/browser-summary.json)、[原始负载](../../logs/p002-migration-20261125/browser-mqtt.jsonl)、[关闭记录](../../logs/p002-migration-20261125/browser-stopped.json)。最初自动fill未触发change，改用键盘输入后完成；该工具限制未计为产品缺陷或成功输入。
- **未通过的完整回归与验证边界**　两次完整Debug MQTT回归均在原有“W在另一个窗口松开”焦点检查超时；W释放计数已增加，但`peerFocused`为false。首次与浏览器操作重叠，移开浏览器操作后仍复现，原因未在本任务确认。[首次失败](../../logs/check-mqtt-20261125-224231/summary.json)、[再次失败](../../logs/check-mqtt-20261125-224506/summary.json)保留，不能记作完整回归通过。新增显式`-P002Only`复用相同弹量断言，报告列明未执行焦点、100次启停、通用故障和重连；没有改焦点产品代码或删减默认检查。官方设备、实机和生产Mosquitto仍未验证，留现场任务。
- **问题与后续**　P-002的软件迁移及本地验收已完成，问题标为“已解决”，无新增协议问题。更新01/02/03/05/06/07/08/09/10/11/12及本记录；旧六项日期/样例保持历史语境。写入时发现P-003已有同日新说明，完整保留该说明、对应范围和最新需求汇总；本任务未实施P-003。REQ-017其余控制状态、伤害/控制度等仍部分完成，需求总数不因本次切片改变；后续按用户选定任务推进，不提前执行T-022。

### 2026-11-25 P-003 补充 ID 优先与类型备用的触发条件

- **范围与改动：** T-074 文档维护。在 [P-003](09_Open_Questions.md#p-003机器人类型数字编码) 保留此前原话并追加本次说明，明确先判断 `robot_id`，仅在 ID 缺失或无法识别时使用 `robot_type`；两者都无法识别时保持未知。补充有效 ID 与类型错配、无 ID 但类型已知的例子，同步 AGENTS 的后续执行要求。此前类型与去阵营 ID 一致、3/4/5 分别保留、10/11 对应关系继续适用。
- **查看方式与预期：** 无需启动程序，打开 P-003 的最新处理说明；应能直接读懂何时采用 ID、何时采用类型、何时保持未知，以及类型不能覆盖有效 ID 或补造具体 ID、阵营。
- **实际检查：** 只读核对 `RobotStaticData::role()`，现有代码已在 ID 能识别时返回其角色，否则才读取类型。静态核对新增原话、旧处理记录、链接及修改范围；本轮未修改程序，未启动客户端、模拟器或运行程序测试。
- **尚未完成/未验证：** 本次澄清不改变 P-003 部分完成的状态；类型 10/11 的旧例外、一致性与错配检查仍按 T-008 后续实施，T-019 引用相同规则。历史验证范围、需求统计和已选下一开发任务保持原记录。

### 2026-11-25 P-003 明确类型与去阵营 ID 一致

- **范围与改动：** T-074文档维护。将用户原话写入[问题记录](09_Open_Questions.md#p-003机器人类型数字编码)，明确有效`robot_id`优先、`robot_type`备用且数值与去阵营ID相同。补红蓝例子、3/4/5不能合并、10/11按既有ID表对应基地/前哨、错配与缺失/未知处理；保留11-01及后续检查历史。同步AGENTS和相关来源、需求、协议、参照、路线、任务、验收、架构及检查说明。
- **实际代码核对：** `BasicData.h`已有ID优先/类型备用，但类型后备只识别1～9；`BasicCodecCheck.cpp`仍断言10/11未知。模拟器`state_manager.py`默认、切换和同步按去阵营编号赋值，并拒绝与当前ID不匹配的输入。客户端保留错配原值，但尚未单独检查两字段数值相等，不能把角色判断正确当成数据符合约定。
- **启动方式与预期：** 从开发入口读取规划及实际源码，只编辑Markdown；预期记录清楚“最新办法已确定、程序尚有差异”，没有启动客户端、模拟器、Broker或运行程序测试。
- **实际检查：** 文档静态核对用户原话、旧日期记录、标题与链接、表格和状态统计；本轮变更仅为规划文档及AGENTS。REQ-008按新要求改为部分完成，当前需求5项已完成、34项部分完成、41项未实现；旧审计基线不回写。
- **尚未完成/未验证：** T-008需补10/11类型后备、相等关系与错配/缺失/未知检查，并回归原12台样本；T-019沿用同一规则。其余角色网络覆盖和RM27官方设备验证仍未完成，不以本轮记录代替。P-001八项雷达、P-002己方四项弹量及其他开发安排保持各自范围，不扩展模拟器可选名单。

### 2026-11-25 P-002 确定己方四项弹量迁移办法

- **用户决定与范围**　按用户最新说明，沿用 RM26 模拟器按己方名单顺序发送、客户端按相同顺序接收的逻辑，RM27 的 `GlobalUnitStatus.robot_bullets` 改为红方 `[1,3,4,7]`、蓝方 `[101,103,104,107]` 四项，移除本列表的 2/102、6/106 占位，不附加敌方弹量。完整原话和执行办法写入 [P-002](09_Open_Questions.md#p-002全队弹量数组对应关系)。本轮为 T-074 文档维护，关联 REQ/T/AT-017 及协议、模拟器检查范围。
- **文档改动**　更新 09 当前结论、总览、最新说明、顺序表、待修改位置及旧六项证据的历史语境；同步 AGENTS、01 依据、02 需求、03 协议矩阵、04 参考处置、06 基线安排、07 任务、08 验收。10 增加历史审计时效提示，11/12 明确现有代码和检查仍为六项。P-001 只修改对 P-002 的交叉范围说明，雷达八项目标保持。
- **源码核对**　只读旧发布器和 `GameData::updateGlobalUnitStatus`，以及 RM27 发布路径、`bulletSlots/bulletRobotIds()`、`BasicCodec`、`ClientViewModel` 和网页。确认实际基础发布循环、映射、长度校验及文案仍为六项，不能只改旧辅助名册。待迁移范围包括实际发送、按 ID 取值、接收和网页说明、现有离线与 MQTT 样本。第12字段 `repeated int32` 和有符号原值处理保持；八项血量、独立动态弹量、八项雷达、P-003 类型及其他消息共用的内部状态不因弹量名单而截短或重排。
- **查看方式与预期**　无需启动程序。打开 P-002 的“2026-11-25 最新处理说明”，应能看到只含己方的四项对应表，并明确当前六项程序与未来四项目标的差别。旧六项负数样例及网络记录保留原数值和日期，不能用它们代替四项迁移检查。
- **实际检查**　静态脚本确认最新用户引文逐字一致、原四段引文及旧六项历史检查表保留；P-003 起的后文与本轮开始时全文一致，P-001 仅改交叉引用，八项血量、03雷达整节及 HW-03/HW-22/HW-29 未改。09 的 54 个本地/内部链接、旧标题锚点与证据入口有效，相关表格列数和红蓝四项目标一致。独立语义、现行六项要求复扫及链接审查通过。
- **结果与后续**　只修改文档，没有修改产品代码、原始 PDF 或旧项目，没有构建、运行测试或重新验证 RM26 通信。P-002 记为“四项办法已确定，RM27 迁移及检查待完成”；REQ-017 保持部分完成，需求汇总仍为 6/33/41。后续 T-017 切片按此迁移并验证；本聊天继续记录问题办法，当前程序下一小步仍为 T-022。

### 2026-11-25 RM26 全队弹量数组实际处理答疑

- **范围与改动**　回答旧 `GlobalUnitStatus.robot_bullets` 的生成、归属和实际用途，属于 T-074 文档核对，关联 T-017/020/063 与 P-002；补记 [P-002](09_Open_Questions.md#p-002全队弹量数组对应关系)。接受用户确认的 RM26 通信基准，读取源码用于说明实际处理，不另设旧通信验证前提。未改旧项目或 RM27 产品代码、原始 PDF、需求状态和用户处理决定。
- **依据与检查**　读取开发入口、路线、进度和问题记录，搜索旧字段所有手写收发代码；独立核对客户端按血量长度选名册、负数归零/16 位转换、与动态弹量共用字段，以及 HUD/补给面板的消费。读取本地 2026 通信 PDF53–54、固定 2027 通信 PDF55–56，渲染并目视旧 PDF53。写入前发现 P-001 与 AGENTS 已有最新说明，重新读取并保留；此次只补 P-002 与本条进度，没有覆盖 P-001 的八项迁移决定。
- **样例复现**　在 RM27 根目录运行 `.\simulator\.venv\Scripts\python.exe -B logs/robot-bullets-analysis-20261125/capture_simulator_samples.py`。用受控八台状态、真实旧发布函数/旧 pb2 和本地发送替身，预期红蓝各六项，缺项补 0、负数保留；动态 `remaining_ammo` 单独取 999。无需 Broker、Qt 或官方设备。
- **实际结果**　离线执行与断言通过，红方 `[11,0,33,0,66,-7]`、蓝方 `[1011,0,1033,0,1066,-107]`；全局包均十二项血量、六项弹量、同名 Topic/QoS 1，动态独立值均为 999。字段 descriptor 为第 12 项 repeated int32。证据见 [实际样例](../../logs/robot-bullets-analysis-20261125/simulator-samples.json)和[复现脚本](../../logs/robot-bullets-analysis-20261125/capture_simulator_samples.py)。客户端转换、覆盖及界面影响为源码说明，未新增 Qt 运行场景；新增文档链接及证据指纹完成静态核对。
- **边界与后续**　此次说明旧项目行为，不修改 P-002 六槽约定和 RM27 既有原值分别保存方式，也不影响 P-001 的新八项雷达方案。没有新增问题编号或迁移完成结论，下一程序小步仍为 T-022。

### 2026-11-25 P-001 确定 RM26 通信基准与 RM27 八项迁移办法

- **用户决定与范围**　用户明确 RM26_Client 通信已完成官方设备调试并在 2026 赛场使用，作为可靠标准接受，后续不再重复质疑。P-001 的 RM27 客户端接收、模拟器发送沿用该实现；每方名单从 `[1,2,3,4,6,7]` 改为 `[1,3,4,7]`，先敌后己共八项，1/101 为重装，不保留工程或旧无人机的列表位置，不为集群补造编号。原话及完整办法已写入 [P-001](09_Open_Questions.md#p-001雷达消息)。本轮属于 T-074 方案记录，关联 REQ/T/AT-044 和协议契约追溯。
- **文档改动**　更新 09 总览、当前结论、最新说明、执行办法及历史证据的时效；同步 AGENTS 的可靠基准和 P-001 约束、01 资料依据、02 需求、03 协议矩阵、04 参考处置、06 路线依赖、07 任务、08 验收。10 的原审计仅增加最新决定提示，旧审计数字和十二项事实保留历史日期。既有旧界面静态分析不作为否定 RM26 通信或要求先重新验证旧项目的依据。
- **源码核对**　只读指定旧 proto、发布器、客户端接收与当前 RM27 模拟器，确认 `robot_info=1` 及 x/y/标识三个 uint32 子字段、同名 MQTT Topic、QoS 1、先敌后己和厘米换算方式。当前 RM27 模拟器仍发十二项，客户端雷达尚未接入；这是待执行的迁移内容。读取代码用于准确记录既有做法，未运行旧项目、复验旧通信或修改源代码；两季 PDF 章页沿用已有核对记录，本轮未修改或重新提取原文。
- **查看方式与预期**　无需启动程序。打开 P-001 的“2026-11-25 最新处理说明”，应能直接读到可靠基准、八项列表及后续实施步骤；对照 REQ/T/AT-044 时均应为同一目标。红方顺序 `[101,103,104,107,1,3,4,7]`，蓝方顺序 `[1,3,4,7,101,103,104,107]`。
- **实际检查**　静态脚本确认新用户引文逐字一致，原三段引文和原有证据链接完整保留，P-002 起的其余问题全文与本轮开始时一致；09 的 52 个本地/内部链接通过，原标题锚点保留。需求、任务、验收的八项顺序一致且状态仍为未实施；P-002 六弹量槽、P-003 类型约定、HW-03/HW-22 硬件行未改。独立语义与链接复核通过，现行规划没有再将十二项作为 RM27 雷达目标，剩余十二项均有旧代码、历史或其他接口语境。
- **结果与后续**　P-001 记为“处理办法已确定，RM27 迁移及检查待实施”，没有新增问题编号。没有构建、运行或实施 RM27 雷达代码，不把用户确认的 RM26 既有验证经历写成 RM27 已完成结果。需求完成统计保持 6/33/41；后续 T-044 按本办法实施，当前程序路线的下一小步仍为 T-022，本聊天继续按用户描述维护问题解决办法。

### 2026-11-25 RM26 雷达消息收发及官方示例对照

- **范围与改动**　按用户要求查找旧 `RadarInfoToClient` 收发代码并结合官方示例分析，属于 T-074 文档核对，关联 T-044/063 和 P-001。补充 [P-001](09_Open_Questions.md#p-001雷达消息) 的实际 schema、12 项归属、发送触发与客户端处理、两季数组差别和旧实现限制；新增本轮证据。未修改两项目产品代码、原始 PDF 或用户既定处理方案，未提前实施雷达接收。
- **原文与源码检查**　用 bundled Python / pypdf 读取本地 2026 通信 PDF47、66–67 和固定 2027 通信 PDF50、68–69，pdftoppm 渲染并目视 2026 PDF66、2027 PDF68–69；保存原文与 SHA256。只读核对旧 proto、网页事件/统一状态/发布器/模拟引擎、两条 MQTT 接收路径、`GameData::updateRadarInfo` 和地图消费链。确认旧线上列表为 12 项，即使默认状态只有 8 台也补零占位；旧客户端没有正确的 8 项兼容映射，标识 1/2 的普通小地图显示也未区分。
- **离线复现与预期**　在 RM27 根目录运行 `.\simulator\.venv\Scripts\python.exe logs/radar-analysis-20261125/capture_simulator_samples.py`。脚本以受控状态调用旧发布器和旧生成的 Protobuf，使用本地替身截获发布；预期红方视角固定 12 项、坐标米转厘米、目标标识保存、同名 Topic/QoS 1，x/y/angle 形参不覆盖统一状态。无网络、服务器线程、Qt 窗口或官方设备参与。
- **实际结果**　脚本运行及断言通过。蓝 101 的 12.34/5.67 米、标识 1 变为 1234/567/1，第一子结构 hex 为 `08d20910b7041801`；第二样例的 0/0/2 保留；两包均 12 项、QoS 1。确认外层第 1 字段为 repeated 子消息，三个子字段没有 optional presence。证据位于 [simulator-samples.json](../../logs/radar-analysis-20261125/simulator-samples.json)、[复现脚本](../../logs/radar-analysis-20261125/capture_simulator_samples.py)、[官方来源摘录](../../logs/radar-analysis-20261125/official-sources.json)。文档新增段落、链接及来源指纹另作静态检查。
- **边界与后续**　P-001 保持“方案已明确，RM27 待实现和验证”；官方完整 schema 和设备行为未验证。旧接收与地图是源码分析，没有运行客户端端到端场景；模拟器离线编码不能代替网络/官方验证。需求状态保持，程序下一小步仍为 T-022。

### 2026-11-24 RM26 静态类型字段实际作用答疑

- **范围与改动**　回答旧客户端 `RobotStaticStatus.robot_type` 实际用途，属于 T-074 文档核对，关联 T-008/019 和 P-003；在 [P-003](09_Open_Questions.md#p-003机器人类型数字编码) 补记原始字段、ID 优先判断和内部类型用途的区别。只读旧项目，未改两项目程序、原始协议或既定处理决定。
- **查看方式与预期**　无需启动程序。查看旧 `src/core/GameData.cpp:34、1979、2078、2169`，沿内部类型追到 Tab 数据与 `CentralAimingHUD.qml`，沿飞镖在线状态追到 `SiloControlPanel.qml` 及开闸/发射请求；预期明确什么条件下第 5 字段真正影响结果。
- **实际检查**　用 `rg` 全文搜索旧项目 `robot_type` 的手写代码，逐段核对接收日志、类型转换、静态写入、动态归属和模拟器赋值；独立复核界面消费链。确认 ID 尾号 1～7 优先返回，飞镖 8/108 的类型 8 能进入独立在线状态分支，普通机器人内部类型影响名称/头像/射速与 HUD 显示。主界面角色选择基于所选 ID，静态类型不修改当前机器人 ID。以上为源码核查和分支推导，未构建、运行旧客户端或重做网络/设备验证。
- **结果与边界**　已有 P-003 处理和状态保持，无新增问题编号；内部类型的用途不等于原始字段在正常 ID 下独立决定这些行为。新补文档段落及链接完成静态检查，需求状态不变，下一程序小步仍为 T-022。

### 2026-11-24 机器人状态归属与官方发送方式答疑

- **范围与改动**　回答用户关于 `RobotDynamicStatus`、`RobotModuleStatus`、`RobotPosition` 所属机器人和官方发送方式的问题，属于 T-074 文档核对，涉及 T-009/019/020/021/040 的已有依据；在 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射) 补充消息自带 ID、连接身份及服务端分发的区别。未推进其他开发阶段，未改产品代码或原始 PDF。
- **查看方式与预期**　无需启动程序。对照固定通信 PDF47～49、60～64、80～84，与当前 `rm27_base.proto`、`MqttDataSource.cpp`、`ClientSession.cpp`、模拟器 `mqtt_publisher.py`，预期能分别说明文档定义、客户端实际做法及官方未验证项。
- **实际检查**　用 bundled Python / pypdf 读取相关完整页面，用 pdftoppm 渲染并目视 PDF47、64；确认前两类无机器人 ID，位置第 5 字段为 `robot_id`，三类方向均为服务器到终端，动态 10 Hz、模块和位置各 1 Hz、最高 QoS 1。源码复核确认 clientID 使用配置机器人编号，六条精确订阅不含位置，动态/模块只在静态身份匹配且新鲜时接纳；模拟器没有按订阅端 clientID 定向分发。检查属于原文与源码核对，未执行构建、运行测试或官方设备测试。
- **结果与边界**　P-007 继续待确认/未验证，P-004 的位置坐标单位及基准继续待确认；未新增问题编号或变更需求状态。静态身份检查无法给混入同一数据流的无 ID 报文补出逐包来源，不能当作官方路由的验证。位置消息仍未接入，下一程序小步仍为 T-022。

### 2026-11-24 问题说明细化与后续写法要求

- **范围与改动**　按用户“问题描述要清晰，后续也按此要求”的反馈，继续完成 REQ-074 / T-074 / AT-074 文档维护切片。将 [09](09_Open_Questions.md) 的 P-001～009 分别写成“功能用途、文档已知内容、具体缺口、影响、需要确定的事项”，总览改为可直接理解的问题句；补充数组位置、字段编号与类型值、坐标基准、限制执行责任、席位授权和数值/字符编码的通俗说明。官方视频待验证项也补充使用场景及具体检查对象。
- **后续要求**　新增 [问题描述的写法](09_Open_Questions.md#问题描述的写法后续统一执行)，同步更新新增条目模板；[AGENTS.md](../../AGENTS.md) 的问题登记条款增加同一要求及链接。以后不能只用字段名、页码或“待确认”代替问题说明；可能影响与实测故障、原文事实与示例须分别表述，由 Codex 负责整理和自查。
- **依据与查看方式**　已查阅开发入口、路线、任务、当前进度、问题记录和 03 既有字段核对，并只读查看当前静态类型及 MQTT 接收代码。直接打开 09，预期无需阅读源码即可理解各问题具体缺什么、影响哪里及需要确定什么。本轮沿用已记录的原文核对，不新增官方解释或用户处理决定，无需启动程序。
- **实际检查**　Python 静态核对通过：九项各有五部分问题说明，九条当前结论及三段用户原话与本轮修改前逐字一致；原有 39 个去重链接目标及全部旧标题锚点保留；09 和 AGENTS 共 58 个本地/内部链接检查通过，表格列数一致。AGENTS 除新增一条维护要求外，其他文字未改；Git 空白检查通过。
- **结果与边界**　修改仅涉及 09、AGENTS 和本条进度记录。未新增问题编号，P-001～009 的处理决定、实施状态和验证边界保持；未改产品代码、原始 PDF、业务需求或验收标准，未构建、运行程序或进行官方设备验证。当前需求汇总仍为 6 项已完成、33 项部分完成、41 项未实现。
- **后续**　本聊天继续根据用户逐条说明更新处理办法；未来登记或修改问题时执行新的描述要求。程序下一小步仍为 T-022，本轮未实施。

### 2026-11-24 共同问题记录结构整理

- **范围与改动**　按用户要求完成 REQ-074 / T-074 / AT-074 的文档维护切片，重整 [09 共同问题记录](09_Open_Questions.md)。建立 P-001～009 的完整总览，将每条的当前结论、原文问题、用户说明、执行办法、已有检查及下一步集中记录；跨问题的资料、现场验证边界和历史证据单独归类。保留三段用户原话及其日期、适用范围，明确旧“Qt 未验证”和旧资料缺失记录的历史语境。
- **依据与核对**　已阅读开发入口、路线、任务、当前进度和原问题记录，并只读核对当前静态类型解释、六条 MQTT Topic 与 QoS 上限的源码。沿用既有原文核对和检查证据，本轮没有重读 PDF、改动协议含义或给出新的处理方案。
- **查看方式与预期**　直接打开 09，从总览点击问题编号，先看当前结论，再看处理办法、已有检查和下一步；需要原始证据时沿条目链接查看。此次无需启动客户端、模拟器或 Broker。
- **实际检查**　Python 静态核对确认 P-001～009 各有一条详情且顺序完整，三段用户原话逐字一致，10 张 Markdown 表格列数一致，无异常替换字符。独立语义审查确认处理决定、状态和实质范围未变；链接审查覆盖被忽略的文档，既有 86 处入站引用涉及的 10 种锚点均有效，历史依据及检查证据入口保留，本地文件和标题链接通过。原有开发入口链接也已保留。
- **结果与未验证项**　只修改 09 和本条进度记录；未新增 P 编号，涉及 P-001～009 的当前结论均保持。未修改产品代码、原始 PDF、需求/任务/验收标准，未构建或运行程序，不增加任何官方设备或实机通过结论；需求汇总仍为 6 项已完成、33 项部分完成、41 项未实现。
- **后续**　本聊天继续按用户逐条描述维护问题处理办法。程序开发的下一小步仍为页首 T-022，此次未提前实施。

### 2026-11-23 步兵本机接收自检清单

- **目标与现状**　按上轮下一小步实施S5 / REQ-080 / T-080 / AT-080，复用REQ/T-014/021/058及视频链路，补对应AT-063/064/065验证。开工`main=70d2206`，工作区干净，fetch后远端同版本；未发现上轮待修的相关产品问题。在`codex/infantry-receive-self-check`完成本切片，不扩展控制器/其他赛事消息。REQ-080整体部分完成，6完成/33部分/41未实现。
- **依据**　重读固定通信PDF47/48、60–64，制作PDF47–48/78及现场条款、规则PDF62–64/128/130、参赛PDF35；四份固定PDF指纹与T-021一致，原文件未改。P-003指定的两季静态消息/附录ID、RM26客户端和模拟器实际代码已重读，仅复用既有身份约定。步兵9项适用模块、42mm两项不适用；装甲仅整体状态。1秒视频及3秒身份/模块是本地工程诊断门槛。[来源/指纹](../../logs/t080-basis/sources.json) · [依据审查](../../logs/t080-basis/review.json)
- **实际实现**　运行信息页新增22行自检：6项链路/身份/模块汇总、11字段逐项、5项现场未验证；按宽度单/双列显示。MQTT订阅成功不代替数据，静态身份缺失/错配/过期阻止模块就绪；模块0/2分别说明离线/安装不规范，缺失不当在线。UDP、完整帧各记真实单调时间；解码使用结构化健康状态及实际新像素，历史累计数不保持就绪。MQTT重连与视频分别判定；停止和失败清时刻、回收既有解码资源，重开等新样本。清单结果变化时才通知界面，没有新增线程或业务发布。[自检投影](../../libs/presentation/ReceiveSelfCheck.cpp) · [正常入口](../../apps/client/ClientApplication.cpp) · [界面](../../apps/client/qml/pages/DiagnosticsPage.qml)
- **模拟器与协议范围**　复用正常模块编辑/1Hz周期/停单Topic及真实UDP发送器；本轮无需改模拟器后端、网页或线上`.proto`，没有新增私有字段。手测文档和自动检查同步更新。控制器、官方授权、硬件安装、真实图源和现场条件始终未验证，不能给比赛合格结论。
- **启动及预期**　根目录`.\scripts\build.ps1 -Configuration Release`；`.\simulator\scripts\check.ps1 -Runtime`，未运行时打开Docker Desktop并`.\simulator\scripts\start.ps1 -CurrentRobotId 3`。网页选红3；另终端`.\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile configs/infantry.example.json -LogDirectory logs/manual-selfcheck`。进入运行信息查看清单；未提供模块/无视频不就绪，网页改0/1/2逐项反馈，停模块至少4秒变过期而HP仍可更新，停流及恢复独立反馈，停止重开等新数据。本轮未改后端，可复用已有默认服务。[完整手动启动/测试/关停](../../simulator/scripts/README.md#手测步兵本机接收自检t-080)
- **L1 独立契约/状态**　Debug和Release构建通过，CTest各12/12通过，耗时51.02/49.90秒。新增`receive_self_check`覆盖未收到/0/1/2/字段缺失、身份3000ms过期/拒收及清理、单模块过期、仅有效UDP/完整帧/解码的区分、静默过期、绑定/读取/解码错误、MQTT重试而视频继续、停止重开及官方/预览边界。既有实际像素交付测试补解码健康signal/Waiting/Stale/Stopped，原独立协议字节与模块测试保持通过。[Debug构建](../../logs/t080-debug-build.log) · [Release构建](../../logs/t080-release-build.log) · [Debug CTest](../../logs/t080-debug-ctest.log) · [Release CTest](../../logs/t080-release-ctest.log)
- **L2 单侧**　`python -m simulator.tools.check_module_status`8/8通过，含实际发布函数独立11字段字节、非法值/缺失、1Hz暂停恢复和Socket.IO；`python -m simulator.tools.check_video_datagrams`通过，两种真实UDP发送入口的固定分片、≤1400、坏源、正常发送和资源回收均通过。[模块](../../logs/t080-simulator-module-check.log) · [视频](../../logs/t080-simulator-video-check.log)
- **L3 正常Qt闭环**　`python tests/check_receive_selfcheck.py --configuration Release`及`python -X utf8 tests/check_receive_selfcheck.py --configuration Debug --window-width 820`均首次通过；每版21项自检观察，另有工作台血量/播放/清空及像素检查。隔离Broker和正常模拟器Socket.IO→周期MQTT→正常run.ps1窗口，模块实际字节与独立literal一致；0/1/2/缺失/不适用/过期/身份错配恢复均正确。固定大端缺片包不冒称组帧成功，缺参数集普通帧不冒称解码成功，完整红片→静默→蓝片恢复，流中停止清空、重开不留旧值。各版3次连接、18条精确QoS1订阅、业务PUBLISH均0。Release1160双列、Debug820单列截图可读。测试窗口/临时服务均关闭。[Release报告](../../logs/check-receive-selfcheck-20261123-204429-246219/summary.json) · [Debug报告](../../logs/check-receive-selfcheck-20261123-204554-452196/summary.json) · [完整清单画面](../../logs/check-receive-selfcheck-20261123-204429-246219/selfcheck-local-ready.png)
- **旧入口回归和资源**　Release `tests/check_link_snapshot.py`通过正常保存、实时MQTT/视频、静默/停止重开、锁文件保存失败与恢复，说明新增清单后原诊断保存入口仍可用。[快照报告](../../logs/check-link-snapshot-20261123-204709-631590/summary.json)。`.\scripts\check-mqtt-receive.ps1 -Configuration Debug -SkipBuild -Cycles 10`通过19场景，含真实Broker停启后4027ms重订阅、拒绝/超时/迟到/旧会话隔离、10次启停和全程零业务发布。[MQTT报告](../../logs/check-mqtt-20261123-204750/summary.json)。本轮自建Qt、临时Broker/网页、视频线程/socket均回收；结束无RM27_Client进程。默认8000/3333服务未重启/停止，前后instance均为`7ebd9297c9594890b4850bb628f40c51`且MQTT握手/HTTP健康正常。[资源前](../../logs/t080-runtime-before.log) · [资源后](../../logs/t080-runtime-after.log)
- **复核、未完成和问题**　独立源码审查无阻塞缺陷，`git diff --check`通过；本轮没有新增产品测试失败。REQ-080完整控制源/其他席位自检仍未完成；官方设备、机器人实机、物理安装/控制源、真实图源片号/码流边界、现场授权及目标机长期性能未验证。P-003仅复用指定约定，P-007/P-005及视频实机边界保持，P-009采用正文QoS上限；P-001/P-002不扩大实施范围，无新增P编号。[问题记录](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突) · [代码审查](../../logs/t080-basis/code-review.json)
- **规划维护和下一步**　更新06/07下一切片及依赖、08本轮验收、09验证边界、11自检结构与当前六类数据说明、12启动和本页。02/07/08带日期历史审计状态保留；02需求边界和03线上协议未变。修正12入口及11现行说明中遗留“五类/其余三类”的过时文字，历史记录不重写。下一小步为页首T-022，本轮到此结束；`docs/planning`与`logs`沿既有忽略规则仅保存在本机，代码/测试/手测指南纳入Git。
- **最终交付**　需求表复算6/33/41、80项合计正确，本条21个本地文件/证据链接均存在，[规划检查](../../logs/t080-planning-check.json)。已本地提交`e7431da`（`feat(self-check): 添加步兵本机接收自检清单`），工作分支快进回`main`并推送GitHub；`git ls-remote`确认远端主线与本地同为`e7431dab1e99d3243fdb7e8896948628db6838c5`，工作区干净。[提交](https://github.com/zwz-2021/RM27_Client/commit/e7431dab1e99d3243fdb7e8896948628db6838c5) · [Git核对](../../logs/t080-git-result.json)。聊天标题已改为“完成步兵本机接收自检”。

### 2026-11-21 机器人模块状态与42mm安装权限闭环

- **目标与现状**　S5 / REQ-021 / T-021 / AT-021，支撑REQ/T-006/007/010/011/014/015/062/063/064，不提前实施T-080。开工`main=563adf9`、工作区干净，核对上轮快照Debug/Release报告及当前源码，没有待修的相关产品失败。遵循06在`codex/robot-module-status`开发，远端fetch仍为563adf9。REQ-021按已定义的本地软件范围完成，总计6完成/32部分/42未实现；官方接入和实机归REQ-071/072未验证。
- **依据与规划纠正**　直接提取并目视通信PDF63–64，核对PDF47/48频率方向/QoS，制作PDF47–48表3-3（RMUC）、PDF78 RFID接口对应及规则PDF109权限与安装的区分。四份固定PDF指纹与上轮一致且原文件未改。参赛手册只核对指纹，本轮没有新增参赛流程。原计划“各装甲独立值”不成立：`armor=7`只有一个uint32，03原表正确；本轮展示整体原值、不拆分或复制四块。这是规划纠正，不新增协议疑问。[原文、指纹](../../logs/t021-basis/sources.json) · [协议原页](../../logs/t021-basis/communication-63.png) · [独立审查](../../logs/t021-basis/review.json)
- **客户端实现**　共享proto及`RobotModuleData`/`BasicCodec`保留11项optional uint32，第1–10只允许0/1/2，第11只允许0/1；坏包整条拒收不刷新旧数据。第六Topic精确QoS1订阅、邮箱有界，模块仅在本会话匹配且新鲜的静态身份后接收；独立3秒工程过期，错身份/重连/停止清理。Qt逐行显示角色适用、缺失、过期和原值；安装权限不表示安装成功。诊断快照加入模块Topic。页脚及网页旧五类/旧版工具提示同步修正。[契约](../../libs/protocol/CONTRACT.md) · [展示](../../libs/presentation/ClientViewModel.cpp) · [界面](../../apps/client/qml/pages/OverviewPage.qml)
- **模拟器/网页**　迁移至共享新schema，默认全未提供而非伪造全在线；按机器人ID分开保存。网页11项选择和保存反馈，非适用禁编辑，权限无2；后台严格校验、拒绝旧激光/数组装甲/非法数值、拒绝跨机器人旧草稿，失败保留旧状态。保存由唯一1Hz周期发出，不额外即时发布；同一锁内快照先发静态身份再发模块。新增模块周期开关仅为单Topic故障注入，不是官方字段。[发布](../../simulator/server/mqtt_publisher.py) · [状态](../../simulator/server/state_manager.py)
- **启动与预期**　在仓库根目录先`.\scripts\build.ps1 -Configuration Release`。旧8000后端不会自动加载改动，由用户运行`.\simulator\scripts\stop.ps1 -KeepBroker`再`.\simulator\scripts\start.ps1 -CurrentRobotId 3`。打开网页、红3模块卡编辑0/1/2/未提供并保存；另终端`.\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile configs/infantry.example.json -LogDirectory logs/manual-module-status`。应看到六类订阅就绪和下方机器人模块；停模块发布至少3秒后过期，血量仍更新，恢复/停止重开按新数据显示。红1权限/空中不适用的临时个人配置步骤见[完整手测](../../simulator/scripts/README.md#手测机器人模块状态t-021)。
- **L1 独立契约/状态**　Debug与Release构建通过；11项CTest分别11/11（47.23/47.50秒），新增`module_status`覆盖红蓝六角色、身份、缺失/零、过期、重连/停止清理，`protocol_basic`独立手写字节检查11字段及非法权限。另Python/C++基础互操作及P-003全部12台模拟器类型通过，固定protoc29.3生成漂移检查通过。首次CTest早于Debug链接完成，3个进程因文件锁/未就绪未启动，构建结束后全量复跑通过，不算产品失败。[Debug构建](../../logs/t021-debug-build.log) · [Release构建](../../logs/t021-release-build.log) · [Debug CTest](../../logs/t021-debug-ctest.log) · [Release CTest](../../logs/t021-release-ctest.log) · [首次未启动](../../logs/t021-debug-ctest-initial.log) · [互操作](../../logs/t021-basic-interop.log)
- **L2 模拟器单侧**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_module_status` 8/8，覆盖独立11字段字节、逐字段0/1/2/权限0/1、缺失/0、严格拒错、按ID场景/旧草稿、1Hz/停单Topic/恢复/停止、真实Socket.IO handler。既有`check_base_data`10/10，JS语法通过。该单侧字节检查拦截真实发布函数，真实网络另见L3。[模块检查](../../logs/t021-simulator-module-check.log) · [基础回归](../../logs/t021-simulator-base-check.log)
- **L3 正常Qt闭环**　`tests/check_robot_module_status.py --configuration Debug`及Release通过。各版用正常`run.ps1`、隔离AMQTT及网页后台，红1/3/6逐字段缺失/0/1/2/交错原值及角色适用；重装权限0/1、非法枚举/坏包拒收可见、单Topic过期且HP321继续、身份错配/恢复、停止重开。各版6次连接，每次6条精确QoS1订阅，业务发布均0。Release额外通过真实浏览器选择电源2/RFID0/装甲1并点击保存，实看同一Qt显示相应状态，布局可读。独立手写payload与实际网络字节一致。[Debug报告](../../logs/check-module-20261121-223137-246869/summary.json) · [Release报告](../../logs/check-module-20261121-223217-402789/summary.json) · [网页到Qt画面](../../logs/check-module-20261121-223217-402789/qt-module-browser.png)
- **受影响旧链路回归**　` .\scripts\check-mqtt-receive.ps1 -Configuration Debug -SkipBuild -Cycles 10`最终19场景通过，含真实Broker自动重连（4025ms）、订阅拒绝/超时/延迟/旧会话隔离、10次启停及零业务发布；实际捕获10个模块报文全部QoS1，9个间隔为1.0024–1.0124秒。Release `tests/check_link_snapshot.py`通过，六Topic新鲜度/静默/停止重开/锁文件失败恢复及960帧图传保持正确。[MQTT最终报告](../../logs/check-mqtt-20261121-223819/summary.json) · [真实字节与周期](../../logs/t021-wire-timing.json) · [快照回归](../../logs/check-link-snapshot-20261121-223611-672076/summary.json)。原MQTT测试的“丢最后SUBACK”场景仍硬编码旧5主题的4/5确认数，首次失败属测试迁移遗漏；已改为`len(TOPICS)-1/len(TOPICS)`，最终重跑另记，不更改产品门控以迁就测试。[首次回归](../../logs/check-mqtt-20261121-223436/summary.json)
- **最终复核与复验**　独立审查未发现产品缺陷，收紧E2E状态为带数值的整句匹配，避免“离线”误匹配安装异常；三种坏包改为逐包等待各自明确拒收原因，避免最新值邮箱合并造成证据不足。首次严格复跑遇到Qt重建代理时UI Automation返回null，观察器现将其视作未就绪并在既有12秒上限内重读，不能跳过期望。最终Debug/Release均再次通过（各6次连接、36条QoS1订阅、0业务发布），覆盖最后页脚修正后的构建。测试启动的全部Qt窗口、临时Broker/网页/线程/socket已关闭；默认服务前后instance均为`a4b0f222517e4ccca3f9531608c82dca`，MQTT握手与网页健康正常，未重启或停止用户原服务。[Debug最终报告](../../logs/check-module-20261121-223954-570422/summary.json) · [Release最终报告](../../logs/check-module-20261121-224026-111317/summary.json) · [UI观察器首次失败](../../logs/check-module-20261121-223927-444990/summary.json) · [最终Debug构建](../../logs/t021-debug-final-build.log) · [最终Release构建](../../logs/t021-release-final-build.log) · [资源前](../../logs/t021-runtime-before.log) · [资源后](../../logs/t021-runtime-after.log)
- **未验证与问题**　官方设备、机器人模块真实拔插/安装异常、官方42mm安装权限授予、实际操作端授权仍未验证，综合自检T-080尚未实现。沿用P-007官方权限未验证、P-009正文QoS上限；P-002/P-003已重读指定旧代码及两季附录，仅回归既有映射，不扩展约定；P-001未涉及。没有新增P编号。[问题记录](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突) · [旧实现核对](../../logs/t021-basis/p002-p003-reference.txt)
- **规划与版本**　更新02需求边界、03契约解释、06/07下一切片、08验收、09已明确事项、11当前接线、12启动和本页，02/07/08带日期历史状态不改。可随Git获取的契约、检查和手测指南同步更新；`docs/planning`与`logs`沿用既有忽略规则保存在本机，不修改原PDF。本轮已提交`70d2206`（`feat(modules): 打通机器人模块状态与42mm安装权限闭环`），工作分支快进合并回`main`并推送GitHub，`git ls-remote`确认本地/远端main同为`70d2206a76a4461d16ecaf45500ae9b8e429fdf8`，工作区干净。[提交](https://github.com/zwz-2021/RM27_Client/commit/70d2206a76a4461d16ecaf45500ae9b8e429fdf8) · [远端核对](../../logs/t021-git-result.json)。下一步为页首T-080，本轮到此结束。

### 2026-11-21 单次链路诊断快照保存

- **目标与现状核对**　REQ-067 / T-067 / AT-067。开工时 `main` 为 `239d69a`、工作区干净，收尾前 `git fetch origin` 确认与远端无分叉。核对上轮实现、报告和规划，没有相关遗留失败或进度误记。本轮仅完成单次状态快照闭环，复用 T-011/052/053/054/055 的可用接口，REQ-067 仍部分完成；总表保持 **5 项完成、32 项部分完成、43 项未实现**。
- **依据**　四份固定 PDF 指纹均与基线一致，直接重读通信 PDF47/48、规则 PDF29、制作 PDF18/19，并目视核对同指纹通信47页。UDP/3334、1080p60 HEVC、大端2/2/4头、整包≤1400以及五类下行消息的频率/最高QoS1均未变。本次 JSON 属本机工程诊断，不添加线上字段、不改变模拟器或 `.proto`。参赛手册只核对指纹，本轮没有新增参赛流程。[本轮原文与指纹](../../logs/t067-snapshot-sources.json)
- **实现**　[LinkDiagnostics](../../apps/client/LinkDiagnostics.cpp) 从会话和视频结构化状态构建白名单 JSON，schema 1、本地带时区及 UTC 时间、单位、最近1000ms定义、64位十进制字符串计数和空值含义均入文件。UDP窗口按保存时刻刷新；解码/控件窗口分别采样，不从UI文案解析。未收到、停止、绑定失败与实测零值分开。排除图像、原始报文、地址、身份ID、配置路径及任意错误文本，只保留错误存在标志。各模块顺序采样，不声称跨线程原子测量或端到端时延。
- **正常接线与生命周期**　运行信息按钮→展示模型→组合根采样→Qt Concurrent纯值后台写盘→`QFutureWatcher`返回结果。保存时禁止重复入队，退出先停止接收，再等待本次写盘。`QSaveFile` 禁用直接写回退，原子替换本次日志目录内 `link-snapshot.json`，单文件上限32KiB；失败保留旧文件，界面可见且允许重试，不累积连续文件。[界面](../../apps/client/qml/pages/DiagnosticsPage.qml) · [组合根](../../apps/client/ClientApplication.cpp)
- **启动与预期**　仓库根目录先运行 `.\simulator\scripts\check.ps1 -Runtime`；服务未运行时打开 Docker Desktop 后用 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。浏览器打开 `http://127.0.0.1:8000`、选红3并先停流。另开终端运行 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json -LogDirectory logs/manual-snapshot`。在运行信息点保存，反馈路径应为 `logs/manual-snapshot/link-snapshot.json`。播放时速率有值，静默后归零、画面过期但MQTT继续接收；停止速率null，重开零；文件占用失败不破坏旧快照。[完整手测、失败注入与关停](../../simulator/scripts/README.md#手测单次链路诊断快照)
- **L1 独立契约/字节/状态**　`.\scripts\build.ps1 -Configuration Debug -Jobs 4` 与 Release 成功；对应Qt/MinGW环境运行 `ctest --test-dir build/local-debug --output-on-failure` 和 Release 均 **10/10通过**（43.38/42.81秒）。新增快照检查覆盖schema/白名单/最大64位数/各状态/中文路径/超限/目录失败/Windows禁止替换锁/失败保持旧文件/重试/无临时文件积累/忙时拒绝重复。既有真实解码检查补上合并前后速率快照、静默和停止清理，UDP检查在事件循环未刷新时确认保存采样仍已归零。[Debug构建](../../logs/t067-snapshot-debug-build.log) · [Release构建](../../logs/t067-snapshot-release-build.log) · [Debug CTest](../../logs/t067-snapshot-debug-ctest.log) · [Release CTest](../../logs/t067-snapshot-release-ctest.log)
- **L2 模拟器单侧**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams` 通过。命令行和网页后端两条实际UDP发送路径均经过回环实收，核对独立分片、最大1400字节、坏源、正常传输和清理。本轮未修改模拟器发包行为。[发送检查](../../logs/t067-snapshot-simulator-wire.log)
- **L3 真实Qt闭环**　分别执行 `.\simulator\.venv\Scripts\python.exe tests/check_link_snapshot.py --configuration Debug` 与 Release，均通过。从正常启动入口点保存并读取生成JSON，每版覆盖绑定失败、无数据、五类消息、红/蓝播放及静默、写入失败恢复、三次重复覆盖、停止重开。各版实际 **992包、960完整/解码帧**，像素红→蓝，网页血量321→322→323→324实际经MQTT进入同一产品。各版3次连接均为5条QoS1精确订阅，业务发布0。文件锁阻止替换时旧JSON逐字节保持不变，同期血量仍更新；解锁重试成功。独立目录中各场景JSON和截图可追溯。[Debug报告](../../logs/check-link-snapshot-20261121-220910-736077/summary.json) · [Release报告](../../logs/check-link-snapshot-20261121-221005-540595/summary.json) · [保存成功截图](../../logs/check-link-snapshot-20261121-220910-736077/udp-silence.png)
- **复核与资源**　独立代码复核未发现阻止交付的问题，实际查看成功反馈和诊断布局，长路径可读。两版窗口、临时Broker/网页/UDP均正常回收，原默认服务前后实例ID同为 `a4b0f222517e4ccca3f9531608c82dca`，未重启或停止用户服务。构建仅有既存可选Vulkan/Qt6TaskTree提示。功能检查首轮全部通过；Debug启动日志重定向的部分中文编码不可读，但UTF-8 JSON证据与实际界面正常，Release启动日志显式UTF-8。本轮不据此宣称实际磁盘写满或长时间磁盘卡住已经测试。[服务前](../../logs/t067-snapshot-runtime-before.log) · [服务后](../../logs/t067-snapshot-runtime-after.log)
- **未完成/问题**　无新增P编号。沿用 [09 视频实机样本及P-005/P-007](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)：官方片号/码流边界、赛事限制责任、席位授权、机器人实机、重装HDMI、目标机持续性能均未验证。P-001/P-002/P-003 未新增处理或实施范围。REQ-068连续录包、轮转、完整导出未实现，本次快照不能回放报文或视频。
- **规划维护**　更新06/07的下一切片、08快照验收、11线程及数据流、12启动方式、本页及随代码提交的手测指南；02/07/08带日期历史审计列不改，03线上协议与09问题事实未变。下一小步为页首 `RobotModuleStatus`，本轮到此结束。`docs/`和`logs/`按仓库现有忽略规则保存在本机，代码/测试/手测指南纳入本次Git提交。
- **收尾实证与Git**　Python/PowerShell语法、`git diff --check`与暂存区检查通过；本条16个本地链接，以及06/07/08/11/12和手测指南的102个本地链接及锚点均有效。实测快照3394–3565字节，小于32KiB上限。[检查汇总](../../logs/t067-snapshot-summary.json)。代码、测试和手测指南已提交 `563adf9`（`feat(diagnostics): 保存单次链路诊断快照`）并推送 `origin/main`，远端哈希与本地一致，跟踪工作区干净。规划与日志按现有忽略规则留本机，没有把它们称为已推送。

### 2026-11-21 步兵模拟客户端显示最近一秒控件交付帧数

- **目标、范围和现状**　REQ-067 / T-067 / AT-067。开工时本地与远端 `main` 均为 `a12f8ff`，工作区干净；核对上轮源码、两版报告和规划，没有本轮相关未修复遗留或进度误记。复用 T-052 收包、T-053 本机组帧、T-054 后台解码及 T-055 显示，仅增加控件交付诊断闭环。REQ-067 仍部分完成，总表保持 5 项已完成、32 项部分完成、43 项未实现。
- **依据**　四份固定 PDF 指纹均与基线一致，重新读取通信 PDF 第 47/48/62 页、规则第 29 页、制作第 18/19 页并目视核对通信第 47 页。UDP/3334、HEVC/1080p60、大端 2/2/4 头、整包最多 1400 字节及 MQTT 血量字段 1/10 Hz/最高 QoS 1 不变；控件交付是本机工程诊断，不新增线上字段或发送端时刻。[本轮原文与指纹](../../logs/t067-presentation-rate-sources.json) · [协议原页](../../logs/t067-presentation-rate-protocol-page47.png)
- **实际实现**　[SimulationVideoDecode](../../apps/client/SimulationVideoDecode.cpp) 在主线程首次将有效新帧交给 `QVideoSink` 时记录单调时刻，复用最多 1000 个毫秒桶的一秒窗口。后台解码计数保持在 GUI 合并之前。无控件时只保留最新画面，首次挂载未交付帧计一次，同帧重挂及清空不计。同步卸载仍计真实交付，同步停止重开清空旧计数；停止回收后台后再清理。经应用和展示模型接入[运行信息页](../../apps/client/qml/pages/DiagnosticsPage.qml)，宽窗四列、窄窗两列，说明该值不代表屏幕刷新率。模拟器内部、网页发送器与 `.proto` 无需新增行为，沿用已核对的真实发送路径。
- **启动与手测**　仓库根目录运行 `.\simulator\scripts\check.ps1 -Runtime`；服务关闭时先打开 Docker Desktop，运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。网页选红 3 并停止推流，用 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json` 打开本轮已构建客户端。另开 PowerShell 运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --wait-for-keyframe`，按两次回车依次观察红片、无解码起点的普通蓝帧、完整蓝片。预期播放有交付、缺起点为零、恢复变蓝、排空后归零；静默切页不增计，停止为横杠，重开为零。[完整启动、手测与关停](../../simulator/scripts/README.md#手测控件交付速率)
- **L1 独立状态与字节**　`.\scripts\build.ps1 -Configuration Debug -Jobs 4` 及 Release 成功；复核修改后两版增量构建成功。在对应 Qt/MinGW 环境执行 `ctest --test-dir build/local-debug --output-on-failure` 和 Release，均 **9/9 通过**。精确窗口沿用 999/1000 ms 边界；新增合并场景实证后台排出两帧而控件只收到末帧一次，覆盖无控件、迟挂、销毁重挂、静默、重复停止、旧回调及同步卸载/停止重开。单项交付测试分别用时 13.89/14.09 秒，没有放宽超时。[Debug 最终构建](../../logs/t067-presentation-rate-debug-final-build.log) · [Release 最终构建](../../logs/t067-presentation-rate-release-final-build.log) · [Debug CTest](../../logs/t067-presentation-rate-debug-ctest.log) · [Release CTest](../../logs/t067-presentation-rate-release-ctest.log)
- **L2 模拟器单侧**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams` 通过：命令行与网页后端发送器均实际回环收包，覆盖独立分片字节、最大 1400 字节、坏源、正常传输与资源回收。[发送器检查](../../logs/t067-presentation-rate-simulator-wire.log)
- **L3 真实 Qt 录屏闭环**　两版分别运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug` 及 Release，均通过。缺起点时完整帧持续抵达、解码与控件交付均为 0；恢复蓝片时观察到 Debug 3/3、Release 5/5 帧/秒，实际像素红→过期红→蓝，MQTT 血量 321→322→323。主场景 970 包、952 完整帧、480 解码帧；末尾独立三片单帧探针使累计解码为 481，包/组帧窗口已归零时，解码与控件交付准确为 1，再归零。各版静默切页三次，每次五次采样、跨越至少 300 ms，全部为 0。[Debug 报告](../../logs/check-simulated-loss-20261121-215426-329163/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261121-215342-026950/summary.json) · [四项读数截图](../../logs/check-simulated-loss-20261121-215342-026950/decode-rate.png)
- **L3 会话和异常边界**　两版分别运行 `.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Debug` 及 Release，均通过。UDP 绑定失败与停止为横杠，成功绑定和重开从零开始；完整但不可解码字节、坏包及缺片不计控件交付。四组窗口均零业务发布，测试创建的客户端、网页、Broker 与 UDP 端口正常释放。[Debug](../../logs/check-udp-20261121-215507-676453/summary.json) · [Release](../../logs/check-udp-20261121-215524-473324/summary.json) · [窄窗口布局](../../logs/check-udp-20261121-215507-676453/udp-silence.png)
- **复核与修正**　独立代码复核后恢复锁内读取解码计数时刻，避免时钟读取先于工作线程新记录；修正收到帧的同步回调卸载控件时漏计的边界，并补回归。切页检查由立即读一次改为持续采样至少 300 ms，避免界面 100 ms 刷新前的旧值掩盖错误。以上修正均在最终构建、CTest 和四组窗口检查前完成；本轮最终检查无失败。现有可选 Vulkan 头与 Qt6TaskTree 配置提示未阻塞构建。
- **收尾与证据复核**　`git diff --check`、Python/PowerShell 语法和本轮七份文档本地链接检查通过；三份已注明缺失的 11 月 8 日历史导出文件仍不可用，本轮新链接有效。实际查看宽窗四列和窄窗两列截图，文字均可读。默认模拟器检查前后实例 ID 同为 `a4b0f222517e4ccca3f9531608c82dca`，MQTT 握手均成功，未重启用户服务；本轮测试窗口和临时服务均已结束。[汇总](../../logs/t067-presentation-rate-summary.json) · [服务检查前](../../logs/t067-presentation-rate-runtime-before.log) · [服务检查后](../../logs/t067-presentation-rate-runtime-after.log)
- **未完成、问题和规划**　官方片号起点、码流边界、现场席位授权、机器人实机、重装 HDMI、目标机持续性能及完整诊断导出未验证或未实现。无新增 P 编号，沿用 [09 视频实机样本及 P-005/P-007](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)；P-001/P-002/P-003 未新增实施范围。更新 06、07、08、11、12、13 和随代码分发的手测指南，02/07/08 历史审计状态保留。下一小步为单次诊断快照保存，本轮不提前实施。

- **Git 与聊天交付**　代码、检查和手测指南以 `239d69a75d19a2bf36e2e324847b45579287531b` 提交，快进合入本地 `main` 并推送 `origin/main`；远端实时核对与本地一致，受版本控制的工作区干净。提交标题为 `feat(diagnostics): 显示步兵模拟客户端最近一秒控件交付帧数`。规划和证据按现有 `/docs/`、`/logs/` 忽略规则留本机，没有改变忽略规则或把原始 PDF 加入差异。聊天标题为“完成视频控件交付帧率显示”。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/239d69a75d19a2bf36e2e324847b45579287531b) · [两端核对](../../logs/t067-presentation-rate-git.json)

### 2026-11-21 步兵模拟客户端显示最近一秒解码输出帧数

- **目标、范围和现状**　REQ-067 / T-067 / AT-067。开工时 `main` 为 `35d88a4`、工作区干净，核对上轮代码与 Debug 报告一致，没有相关未修复遗留。只复用 T-052 收包、T-053 本机组帧、T-054 后台解码和 T-055 工作台，增加实际像素输出速率；无需先完成全部消息或官方图源支持。REQ-067 仍部分完成，需求总表仍为 5 项完成、32 项部分完成、43 项未实现。
- **依据**　四份固定 PDF 的 SHA256 与历史审计基线一致，重新读取相关原页并查看通信 PDF 第 47 页（印 46）。其 UDP/3334、HEVC/1080p60、大端 2/2/4 字节头、整包最多 1400 字节和无重传定义保持。速率是本机最近 1000 ms 内的实际输出次数，不补造线上字段或发送端时刻。MQTT 血量检查沿用通信 PDF 第 48、62 页的服务器下行、10 Hz、最高 QoS 1、字段 1 optional uint32。[本轮原文与指纹](../../logs/t067-decode-rate-sources.json) · [原页图](../../logs/t067-decode-rate-protocol-page47.png)
- **实现**　[SimulationVideoDecode](../../apps/client/SimulationVideoDecode.cpp) 在后台每次交付像素时记录单调时刻，计数发生在 GUI 最新帧合并之前。复用有界的一秒计数窗口，与待显示槽共用互斥锁；主线程沿用 100 ms 刷新，在[运行信息](../../apps/client/qml/pages/DiagnosticsPage.qml)并列显示。尾帧按输出时刻计入，静默后归零；停止或接收失败先回收后台线程再清理，重开为零。模拟器、网页和协议定义沿用现有路径，没有新增协议或私有业务。
- **启动与手测**　仓库根目录先运行 `.\simulator\scripts\check.ps1 -Runtime`。从关闭状态启动时先打开 Docker Desktop，再运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`；用 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json` 打开已构建的客户端。网页选红 3 并停止推流，另开 PowerShell 运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --wait-for-keyframe`，按两次回车依次测试红片、无解码起点的普通蓝帧、完整蓝片。预期三项速率可分别观察，尾帧结束后都归零；停收显示横杠，重开从零开始。[完整步骤、累计值及关停](../../simulator/scripts/README.md#手测解码输出速率)
- **L1 独立状态与字节**　`.\scripts\build.ps1 -Configuration Debug -Jobs 4` 及 Release 均成功。对应 Qt/MinGW 环境的 `ctest --test-dir build/local-debug --output-on-failure` 及 Release，首轮各 8/9 通过，新增门闩断言失败。证据显示已知三帧是先输出 1 帧、静默排空后再输出 2 帧；原测试错误要求三帧同处一秒窗口。修正为严格核对 1→2→0，保留 GUI 阻塞时零交付、放行后只显示末帧、旧回调跨会话清零和新输入恢复。重新构建该测试并在两版执行 `ctest --test-dir build/local-debug -R '^simulation_frame_delivery$' --output-on-failure` 及 Release，各 1/1 通过；其余八项未改且本轮已通过。1000 ms 精确边界继续由一秒窗口独立检查覆盖。[Debug 构建](../../logs/t067-decode-rate-debug-build.log) · [Release 构建](../../logs/t067-decode-rate-release-build.log) · [首轮 Debug](../../logs/t067-decode-rate-debug-ctest.log) · [首轮 Release](../../logs/t067-decode-rate-release-ctest.log) · [Debug 修复复验](../../logs/t067-decode-rate-debug-delivery-retest.log) · [Release 修复复验](../../logs/t067-decode-rate-release-delivery-retest.log) · [失败定位证据](../../logs/t067-decode-rate-delivery-detail2.txt)
- **L2 模拟器单侧**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams` 通过，覆盖命令行与网页后端发送器、独立回环分片、坏源和资源回收，整包最大 1400 字节。[实际日志](../../logs/t067-decode-rate-simulator-wire.log)
- **L3 正常入口的 Qt 闭环**　两版均运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug`（Release 替换配置）。缺起点段实际读到 Debug 27、Release 39 完整帧/秒，解码均为 0；恢复蓝片后解码非零，实际像素由过期红色变蓝，血量依次为 321/322/323。主片段收到 970 包、952 完整帧，真正解码 480 帧；不把 472 个缺起点帧当成像素。末尾单独发送三片组成的一帧，实测包和组帧窗口已为 0 时，解码输出为 1，再归零，累计为 481。排队、组帧缓存归零，客户端零业务发布，临时 UDP/MQTT/网页端口释放。[Debug 报告](../../logs/check-simulated-loss-20261121-212909-549109/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261121-213100-263151/summary.json) · [窗口逐项读数](../../logs/check-simulated-loss-20261121-212909-549109/window.jsonl) · [尾帧诊断截图](../../logs/check-simulated-loss-20261121-212909-549109/decode-rate.png)
- **L3 会话边界**　两版均运行 `.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Debug` 及 Release。端口冲突、停止为横杠，成功绑定和重开为零；字节可组帧但不可解码、缺片、重复和坏包都不冒充像素输出。零业务发布，端口已释放。[Debug](../../logs/check-udp-20261121-213036-353867/summary.json) · [Release](../../logs/check-udp-20261121-213206-712129/summary.json)
- **L3 补充故障回归与收尾**　Release 运行同一录屏检查的 `--reverse-first-frame`，Debug 运行 `--consecutive-loss`，均通过。前者主片段为 620 包、600 完整及解码帧，静默时三项速率为零；后者 192 个缺片帧没有产生解码输出，128 个超时、64 个超过预算，恢复后主片段为 1004 包、600 完整及解码帧。两者末尾单帧探针均再解码一次且随后速率归零，客户端零业务发布，临时端口已释放。交付前 `.\simulator\scripts\check.ps1 -Runtime` 通过；开始前后默认服务实例 ID 同为 `a4b0f222517e4ccca3f9531608c82dca`，没有重启用户服务。[倒序报告](../../logs/check-simulated-loss-20261121-213236-834903/summary.json) · [连续缺片报告](../../logs/check-simulated-loss-20261121-213352-424458/summary.json) · [服务检查前](../../logs/t067-decode-rate-runtime-before.log) · [服务检查后](../../logs/t067-decode-rate-runtime-after.log)
- **未完成、问题及规划**　官方片号起点、码流边界、席位授权、机器人实机、重装 HDMI 和目标机持续性能未验证。无新增 P 编号，沿用 [09 视频实机样本及 P-005/P-007](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)，未使用 P-001/P-002/P-003 的特殊约定。更新 06、07、08、11、12、13 及随代码提交的手测指南，保留 02/07/08 的历史审计列。下一小步为控件交付帧/秒，本轮不提前实现。
- **最终复核与 Git 交付**　复核生产接线、互斥锁、时钟、停止/失败清理和正式模式隔离，未发现本轮新增待修问题；查看实际诊断截图，三项速率完整可读。七份本轮更新文档的链接检查发现 11 月 8 日三份历史导出文件已缺失，已在原记录旁标注当前不可用；本轮证据链接有效。[验证汇总](../../logs/t067-decode-rate-summary.json)。代码、检查和手测指南已提交、快进合入本地 `main` 并推送 GitHub；两端核对均为 `a12f8ff0a110bbd01d78b7018518a07ba26581a4`，受版本控制的工作区干净。规划和日志按现有忽略规则留本机。聊天标题已改为“完成解码输出帧率显示”。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/a12f8ff0a110bbd01d78b7018518a07ba26581a4) · [本地和远端核对](../../logs/t067-decode-rate-git.json)

### 2026-11-18 步兵模拟客户端显示最近一秒完整组帧数

- **范围和依据**　REQ-067 / T-067 / AT-067。本轮从 `main` 的 `1f4cd14` 开始，工作区干净，上轮两组构建与窗口报告和 13 相符。四份固定 PDF 的指纹与 01 相符。通信 PDF 第 47 页（印 46）规定终端接收 UDP/3334、1080p60 HEVC、无重传，包头为大端的帧号、片号、整帧字节数（2、2、4 字节），整包上限 1400 字节。两项速率均使用本机会话的单调时钟。模拟器、网页和协议沿用既有定义。[原文和指纹](../../logs/t067-frame-rate-sources.json)
- **实现**　[接收器](../../libs/transport/UdpVideoReceiver.cpp)仅在 T-053 对模拟会话的回环分片交付完整帧时计一次。T-052 的有效包计数包含有效的重复分片。两个[一秒计数窗口](../../libs/transport/OneSecondCountWindow.h)按毫秒合并事件，满 1000 毫秒过期。两项共用原有的批量通知，静默至两项归零后停止这项刷新。停止、绑定或接收失败时清理。[步兵诊断页](../../apps/client/qml/pages/DiagnosticsPage.qml)同一行显示包/秒和帧/秒。
- **启动与手测**　仓库根目录运行 `.\simulator\scripts\check.ps1 -Runtime`。需要启动服务时打开 Docker Desktop，运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。运行 `.\scripts\run.ps1 -Configuration Debug -ConfigFile configs/infantry.example.json` 打开客户端。选红 3，网页停流，另开 PowerShell 运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --consecutive-loss`。在“运行信息”观察五秒红片期间两项均有值，缺片期间只有包数持续变化，暂停后两项归零。按回车发送蓝片，完整帧速率应恢复。[完整操作与预期](../../simulator/scripts/README.md#手测完整组帧速率)
- **L1 独立状态与字节**　运行 `.\scripts\build.ps1 -Configuration Debug -Jobs 4` 及对应 Release。在各预设的 Qt/MinGW 环境执行 `ctest --test-dir build/local-debug --output-on-failure` 和对应 Release，均 9/9 通过。测试覆盖 999/1000 毫秒边界、两个来源的乱序与重复片、矛盾头、缺片超时、146 个有效分片拼出且只计一帧，以及停收和同端口重开。配置时沿用现有可选 Vulkan 头和 Qt6TaskTree 缺失提示。[Debug 构建](../../logs/t067-frame-rate-debug-build.log) · [Release 构建](../../logs/t067-frame-rate-release-build.log) · [Debug CTest](../../logs/t067-frame-rate-debug-ctest.log) · [Release CTest](../../logs/t067-frame-rate-release-ctest.log)
- **L2 模拟器单侧**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams`。独立回环实收固定样本为 1400、9、9 字节，覆盖帧号回绕。命令行及网页后端发送器均通过录屏分片、坏源处理和资源回收检查。[实收日志](../../logs/t067-frame-rate-simulator-wire.log)
- **L3 固定字节与 Qt 窗口**　用 `.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Debug` 和对应 Release 运行。三个乱序分片、一个重复片、两个短包显示 4 包/秒、1 帧/秒、丢弃 2。静默后 0/0，单片完整帧恢复到 1/1。等窗口清空再发缺片帧的一片，显示 1/0，随后超时一次。绑定失败或停止为横杠，重开先显示 0/0。两个版本均零业务发布，临时端口已释放。[Debug 报告](../../logs/check-udp-20261118-222314-662139/summary.json) · [Release 报告](../../logs/check-udp-20261118-222305-644397/summary.json)

- **L3 连续缺片与恢复**　Debug 和 Release 均运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug --consecutive-loss`（Release 替换配置名）。16 组各 12 帧故意缺一片，两版窗口都实际读到 **48 包/秒、0 完整帧/秒**，累计完整帧停在 300。工作台保留过期红帧，同时收到血量 322。恢复蓝片后血量更新为 323，总计 1004 个有效包、600 个完整帧、600 个解码帧。192 个缺片帧中 128 个超时、64 个超过在途预算，缓存及解码排队最终为零。[Debug 报告](../../logs/check-simulated-loss-20261118-222350-459393/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261118-222323-823324/summary.json) · [窗口读数](../../logs/check-simulated-loss-20261118-222350-459393/window.jsonl)
- **L3 只停视频**　同一脚本的 `--reverse-first-frame` 在两种构建均通过。红片停发后两项归零时 MQTT 仍更新血量。恢复的蓝片首帧分片倒序，主片段一共收到 620 包、组帧和解码各 600 帧。上述四次录屏检查中客户端均只收数据，零业务发布，测试创建的 UDP、MQTT、网页端口均已释放。默认服务在检查前后为同一实例，两次 MQTT 握手成功。[Debug 报告](../../logs/check-simulated-loss-20261118-222440-770368/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261118-222416-940121/summary.json) · [诊断页截图](../../logs/check-simulated-loss-20261118-222416-940121/udp-silence.png) · [服务检查前](../../logs/t067-frame-rate-runtime-before.log) · [服务检查后](../../logs/t067-frame-rate-runtime-after.log)
- **L4、问题和下一步**　官方图源的片号起点、码流边界、现场席位授权、机器人实机及目标机持续性能未验证。沿用视频实机样本记录、P-005 的限制责任与 P-007 的现场授权，无新增协议疑问。P-001 至 P-003 的特殊处理均未涉及。REQ-067 仍部分完成，总表为 5 项已完成、32 项部分完成、43 项未实现。下一小步为本机模拟解码输出帧/秒，渲染指标与诊断导出另排。更新 06、07、08、12、13，并同步了可随代码获取的手测指南。[问题记录](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)

- **Git 交付**　客户端、回归检查和手测指南已并入本地 `main` 并推送 GitHub。已核对远端与本地提交均为 `35d88a4`，工作区干净。规划与运行证据按仓库现有忽略规则保存在本机。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/35d88a476ea323094fef3f1c45101eb73e9c25e6) · [两端核对](../../logs/t067-frame-rate-git.json)

### 2026-11-18 步兵模拟客户端显示最近一秒有效 UDP 收包数

- **目标、依赖和现状**　REQ-067 / T-067 / AT-067。开工时本地与远端 `main` 同为 `e665aef`，工作区干净。上轮报告中的 620 个有效包与 600 个完整帧是会话累计数。客户端已有 T-052 的校验、累计数和最近包时标，本轮新增滚动一秒统计。同一会话的视频静默诊断复用 T-011 的 MQTT 接收。
- **实现与依据**　[接收器](../../libs/transport/UdpVideoReceiver.cpp)对每个通过原有头部及长度检查的报文记一次。按本机会话的单调毫秒合并同一毫秒内的计数，包龄达到 1000 毫秒时移出窗口，最多保留 1000 组。[计数窗口](https://github.com/zwz-2021/RM27_Client/blob/1f4cd14e56b0c4736f5cbdcc0968cb7ccbe0e3f0/libs/transport/UdpPacketRateWindow.h)沿用接收器的批量通知节奏刷新读数，静默归零后结束窗口刷新。停止、绑定或接收出错时清理窗口。[运行信息](../../apps/client/qml/pages/DiagnosticsPage.qml)在步兵模拟会话中显示包/秒。固定四份 PDF 指纹与 01 一致。通信 PDF 第 47 页（印 46）定义终端 UDP/3334 接收、HEVC、1080p60、无重传、大端 2/2/4 字节头和整包最多 1400 字节。协议给出视频帧率，包/秒取本机实收。规则与制作规范的接入条件、协议原文和指纹见[本轮来源记录](../../logs/t067-rate-sources.json)。本轮复用模拟器、网页和协议定义。
- **启动和观察**　仓库根目录运行 `.\simulator\scripts\check.ps1 -Runtime`。若服务已开，直接打开[网页](http://127.0.0.1:8000)；需要启动时先打开 Docker Desktop，再运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。用 `.\scripts\run.ps1 -Configuration Debug -ConfigFile configs/infantry.example.json` 构建并打开客户端。网页选红 3，切换到 `testdemo.mp4`，开始推流后看“运行信息”的每秒包数。网页只停流应归零，再推流应回升。客户端停止时显示横杠，重开后从零计数。[手动步骤](../../simulator/scripts/README.md#手测最近有效-udp-包距今多久)
- **L1 独立窗口与字节**　用 `.\scripts\build.ps1 -Configuration Debug` 和对应 Release 构建；在对应预设的 Qt/MinGW 环境执行 `ctest --test-dir build/local-debug --output-on-failure` 及对应 Release，均 9/9 通过。[C++ 检查](../../tests/UdpVideoCheck.cpp)覆盖同毫秒多包、包龄 999/1000 毫秒、部分过期和两秒连续输入。独立字节及套接字另验四类坏包、96 个有效包、静默后停止通知、恢复和同端口重开。构建时 Qt 报告可选的 Vulkan 头文件和 Qt6TaskTree 缺失。[Debug 构建](../../logs/t067-rate-debug-build.log) · [Release 构建](../../logs/t067-rate-release-build.log) · [Debug CTest](../../logs/t067-rate-debug-ctest.log) · [Release CTest](../../logs/t067-rate-release-ctest.log)
- **L2 模拟器单侧**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams`。回环独立捕获的固定样本大小为 1400、9、9 字节。命令行和网页后端发送器均通过，覆盖损坏输入停止和资源回收。[抓包检查](../../logs/t067-rate-simulator-wire.log)
- **L3 已知包数与真实窗口**　运行 `.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Debug` 及对应 Release。两个 Qt 窗口均显示绑定失败横杠、绑定后零值。重开后送 4 个有效分片（含重复）和 2 个短包，窗口显示 4 包/秒、丢弃 2、完整帧 1；静默后为 0，再送一个有效包为 1。自开始发送到界面自动化读到零，Debug 为 1.002 秒，Release 为 1.268 秒。两次均验证停止后横杠、同端口重开从零计数、客户端零业务发布、临时端口释放。[Debug 报告](../../logs/check-udp-20261118-220943-746443/summary.json) · [Release 报告](../../logs/check-udp-20261118-220858-757754/summary.json) · [窗口逐段读数](../../logs/check-udp-20261118-220858-757754/window.jsonl)

- **L3 视频停流时核对 MQTT**　运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug --reverse-first-frame` 及对应 Release。在正常启动的同一个步兵窗口，用模拟器网页使用的 Socket.IO 接口改血量。红片停流后累计有效包停在 310，包速率为 0，血量从 321 更新到 322。恢复蓝片后收到 323。两个版本在主片段均实收 620 包、组完整帧与解码各 600 帧，客户端业务发布为 0。验后释放了临时 MQTT、UDP 和网页端口，默认服务前后的实例 ID 相同，两次 MQTT 握手成功。[Debug 报告](../../logs/check-simulated-loss-20261118-221114-517159/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261118-221025-287749/summary.json) · [正常录屏停流时的诊断页](../../logs/check-simulated-loss-20261118-221025-287749/udp-silence.png) · [开始前](../../logs/t067-rate-runtime-before.log) · [交付前](../../logs/t067-rate-runtime-after.log)
- **L4、问题与剩余工作**　官方图源、席位授权、机器人实机和目标机持续性能均未验证。无新增 P 编号。现场限制和授权沿用 P-005/P-007 及 09 中的视频实机样本记录，P-001/002/003 的用户约定未用于本轮。REQ-067 仍部分完成，下一小步为完整组帧/秒，后续还有解码及渲染指标与诊断输出。总表仍为 5 项完成、32 项部分完成、43 项未实现。本轮更新 06、07、08、12、13 及可随代码获取的手测指南。[问题记录](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)

- **Git 交付**　客户端、检查脚本和手测指南已在本地 `main` 提交并推送。核对 GitHub `main` 与本地均为 `1f4cd14`，工作区干净。按仓库忽略规则，规划与运行证据保存在本机。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/1f4cd14e56b0c4736f5cbdcc0968cb7ccbe0e3f0) · [两端提交核对](../../logs/t067-rate-git.json)

### 2026-11-18 本机停流期间的最近有效 UDP 包读数

- **目标及现状核对**　REQ-067 / T-067 / AT-067，依赖 T-052 的有效分片判定和 T-011 的只读 MQTT。开工时工作区干净，主线与远端同为 `d331299`。对照上轮 Debug、Release 报告确认主片段各 600 帧；原接收器保留最近包头，但工作台缺少距今读数。12 中此前仍称本机实时显示待开发的文字已按正常工作台及实测修正。
- **实现与依据**　[接收器](../../libs/transport/UdpVideoReceiver.cpp)在有效包计数增加时用本机单调时钟打点。[展示模型](../../libs/presentation/ClientViewModel.cpp)沿用批量收包通知，静默期间每 200 ms 唤醒刷新，[运行信息](../../apps/client/qml/pages/DiagnosticsPage.qml)以十分之一秒显示。首个有效包前显示等待，停收或绑定失败时显示横杠。本轮无需修改协议定义、网页和模拟器的消息格式。四份固定 PDF 指纹与 01 一致；通信第 47 页（印 46）的 UDP/3334、HEVC/1080p60、无重传及大端 8 字节头（2/2/4）、整包最多 1400 字节继续适用。头中无发送时刻。第 48、62 页的 `RobotDynamicStatus` 为服务器下行、10 Hz、最高 QoS 1，血量是字段 1 的 optional uint32。[来源指纹](../../logs/t067-sources.json)
- **启动及肉眼预期**　在仓库根目录执行 `.\simulator\scripts\check.ps1 -Runtime`。需要启动服务时打开 Docker Desktop，再执行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。用 `.\scripts\run.ps1 -Configuration Debug -ConfigFile configs/infantry.example.json` 构建并打开步兵客户端。网页选红 3，选本机视频依次切换、开始、停止、恢复推流。停流时改血量，在工作台核对新值；回到运行信息观察读数。网页停流后在客户端停止再启动数据源，确认重新等待首包。[完整手测及关停](../../simulator/scripts/README.md#手测最近有效-udp-包距今多久)
- **L1 独立字节及状态**　[固定字节测试](../../tests/UdpVideoCheck.cpp)覆盖短包、超长、只有头和矛盾帧长。首个有效包前时标无效；1400 字节有效包建立时标，随后短包增加丢弃计数且时标与原值相等，新有效包建立更晚时标。重复停止和同端口重开清除旧时标。Debug、Release 构建成功，使用各自预设的 CTest 运行 `--test-dir build/local-debug --output-on-failure` 及对应 Release，各 9/9 通过。构建沿用已有的 Qt6TaskTree 可选依赖提示。[Debug 构建](../../logs/t067-debug-build.log) · [Release 构建](../../logs/t067-release-build.log) · [Debug CTest](../../logs/t067-debug-ctest.log) · [Release CTest](../../logs/t067-release-ctest.log)
- **L2 模拟器单侧**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams`，独立回环接收核对网页后端、命令行发送器的正常输出、坏视频源处理及释放。本轮实收最大整包 1400 字节，测试通过。[实收日志](../../logs/t067-simulator-wire.log)
- **L3 真实 Qt**　分别用 Debug、Release 运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug --reverse-first-frame` 及对应 Release。正常启动器打开一个步兵窗口，红片和蓝片之间只停 UDP。红片结束后有效包数停在 310，网页同用的 Socket.IO 操作将血量从 321 改到 322，窗口收到新值。停流初次采样、继续静默、首段蓝片发完后三次读数，Debug 为 1.1、2.9、1.2 秒，Release 为 1.0、2.7、1.1 秒。蓝片恢复期间收到血量 323。两次主片段均实收 620 包、完整及解码各 600 帧，零业务发布，临时端口已释放。[Debug 报告](../../logs/check-simulated-loss-20261118-205147-286843/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261118-205103-218141/summary.json) · [诊断页实拍](../../logs/check-simulated-loss-20261118-205103-218141/udp-silence.png) · [窗口逐段读数](../../logs/check-simulated-loss-20261118-205103-218141/window.jsonl)
- **会话边界**　另运行 `.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Release` 及对应 Debug。两次实际窗口均经历端口占用、成功绑定、收到有效包与坏包、停收和同端口重开。停止后时间为横杠，重开后显示“等待本会话首个有效 UDP 包”。[Debug 会话报告](../../logs/check-udp-20261118-205243-159212/summary.json) · [Release 会话报告](../../logs/check-udp-20261118-205022-821728/summary.json) · [窗口观察](../../logs/check-udp-20261118-205022-821728/window.jsonl)
- **L4 及剩余**　官方图源、授权席位和机器人现场未验证。REQ-067 仍为部分完成，一秒窗口计数和诊断导出留后续。总表仍为 5 项完成、32 项部分完成、43 项未实现。无新增 P 编号；P-005 的赛事限制与 P-007 的现场授权仍按原记录，P-001/002/003 的特殊约定未用于本轮诊断。已更新 06 下一步、07 切片、08 验收、12 手测和本页。[问题记录](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)

- **交付**　生产代码、回归检查和手测指南已合入本地 `main` 并推送 GitHub，逐一核对两端提交为 `e665aef`。规划与运行证据按现有忽略规则保存在本机。各测试关闭自己启动的资源，交付前复查原先在用的默认模拟器与 Broker，两次 HTTP 健康检查的实例 ID 相同，MQTT 握手均成功。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/e665aef2755540cbe05cd90b8e3c664139839093) · [本地和远端核对](../../logs/t067-git.json) · [开始前服务](../../logs/t067-runtime-before.log) · [交付前服务](../../logs/t067-runtime-after.log)

### 2026-11-18 本机录屏首帧分片倒序恢复

- **目标和依赖**　REQ-056 / T-056 / AT-056。复用 T-053 回环组帧、T-054 解码、T-055 工作台和现有只读 MQTT 会话。变更集中在模拟演示、独立抓包和 Qt 窗口验收。客户端现有组帧器已按片号拼接完整帧，网页继续使用原有停流和发送血量的入口。[组帧器](../../libs/video/VideoFrameAssembler.cpp) · [演示工具](../../simulator/tools/video_loss_demo.py)
- **依据**　重核四份固定 PDF 指纹。通信 PDF 第 47 页（印 46）规定终端接收 UDP/3334、1080p60 HEVC、无重传、8 字节大端帧号/片号/帧长（2/2/4）以及整包最多 1400 字节。模拟片号从零起。第 48、62 页核对只读见证值 `RobotDynamicStatus.current_health`（服务器下行、最高 QoS 1、10 Hz、字段 1、optional uint32）。[四份指纹](../../logs/reverse-first-sources.json) · [协议原页](../../logs/video-decode-start-basis/communication-p47.png) · [相关页原文](../../logs/video-decode-start-basis/protocol-excerpts.txt)
- **手测及预期**　在仓库根目录 PowerShell 运行 `.\simulator\scripts\check.ps1 -Runtime`。服务已运行时打开网页，已停止时先启动 Docker Desktop，再运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。运行 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json`，网页选红 3、停止推流，客户端重开数据源并等待五类订阅就绪。另开终端运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --reverse-first-frame`。红片过期后改血量，按一次回车送蓝片。两段结束后组帧、解码应各为 600，最近完整帧号 599，丢帧和队列均为 0。[逐步手测、构建与关停](../../simulator/scripts/README.md#手测本机录屏首帧分片倒序)
- **L1 独立契约和字节**　以原始蓝片首帧推算每个包头与分片负载，并按实收片号重组。3037 字节与原始帧逐字节相等。分别用正常片序、漏中间片和修改一个负载字节替换正确样本，独立检查均在对应分片处拒绝。[独立检查](../../simulator/tools/check_video_datagrams.py) · [三组反例](../../logs/reverse-first-negative-controls.json)
- **L2 模拟器单侧**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams --reverse-first-report logs/video-reverse-first-wire/manifest.json`。实收首帧 2 → 1 → 0，从帧号 65535 回绕，后续 119 帧均正常，两圈共 124 包。正常网页与命令行发送器、坏源退出及资源释放也通过。另实际启动手测 CLI，静默 2.3 秒后输入回车，同一发送端发出红蓝各 310 包，帧号 300 首次倒序，其余全部逐包匹配，末帧号 599。[独立实收](../../logs/video-reverse-first-wire/manifest.json) · [手测命令实收](../../logs/reverse-first-manual-cli.json)
- **L3 真实 Qt**　分别运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug --reverse-first-frame` 和对应 Release。正常启动的同一窗口显示过期红帧；在首圈蓝片唯一的解码起点分片倒序到达后、第二圈发送前，工作台已显示蓝色，完整和解码数均从 300 到 360。主场景最终收到 620 包，完整、解码各 600 帧，丢帧、缓存和解码排队均为 0。随后额外单独发同一首帧（帧号 600），Qt 末片号为 0，实收包数变为 623，完整和解码均恰增 1。网页同用的 Socket.IO 操作送出血量 321、322、323，在窗口及 Broker 核实；全程一次 MQTT 连接、五条 QoS 1 订阅、零业务发布。停止清屏、临时窗口及端口释放通过。[窗口检查](../../tests/check_simulated_video_loss.py) · [Debug 报告](../../logs/check-simulated-loss-20261118-200135-405393/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261118-200311-422078/summary.json) · [逐段状态](../../logs/check-simulated-loss-20261118-200311-422078/window.jsonl) · [过期红帧](../../logs/check-simulated-loss-20261118-200311-422078/stale-red.png) · [首圈蓝帧](../../logs/check-simulated-loss-20261118-200311-422078/first-reordered-blue.png)
- **构建及回归**　`.\scripts\build.ps1 -Configuration Debug` 和 Release 均成功。按本机预设将 Qt 与 MinGW 的 bin 加入进程 PATH，用预设的 CTest 执行 `--test-dir build/local-debug --output-on-failure` 及对应 Release，两套各 9/9 通过。Debug 复跑旧的连续缺片和等待解码起点两种窗口场景通过。[Debug 构建](../../logs/reverse-first-debug-build.log) · [Release 构建](../../logs/reverse-first-release-build.log) · [Debug CTest](../../logs/reverse-first-debug-ctest.log) · [Release CTest](../../logs/reverse-first-release-ctest.log) · [连续缺片回归](../../logs/check-simulated-loss-20261118-200335-680962/summary.json) · [缺解码起点回归](../../logs/check-simulated-loss-20261118-200403-140684/summary.json)
- **L4 与剩余**　官方源的片号起点、码流边界、设备和机器人现场恢复，以及目标机持续性能均未验证。REQ-056 仍部分完成。无新增协议问题；P-005 的赛事限制和 P-007 的席位、图源授权沿用既有记录。本轮未使用 P-001/002/003 的特殊约定。已更新 06 下一步、07 切片、08 验收、12 手测入口及本页。[问题记录与官方样本边界](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)

- **版本与服务**　演示工具、独立收包、Qt 窗口验收和手测指南已提交并推送到 `main`。首次 HTTPS 推送遇到 TLS 握手失败，用本次命令的 HTTP/1.1 设置重试成功。核对本地和 GitHub 分支均为 `d331299f0cc8d30478f4037c73de1f0ebcdcfa9c`。规划和测试日志沿用仓库忽略规则保存于本机。交付前再次核对默认网页和 MQTT 均可用，与验收开始前为同一模拟器实例。[GitHub 提交](https://github.com/zwz-2021/RM27_Client/commit/d331299f0cc8d30478f4037c73de1f0ebcdcfa9c) · [远端核对](../../logs/reverse-first-remote.json) · [开始前服务检查](../../logs/reverse-first-manual-runtime.log) · [交付前服务检查](../../logs/reverse-first-manual-runtime-after.log)

### 2026-11-18 本机录屏连续 192 帧缺片及恢复

- **范围和依据**　REQ-056 / T-056 / AT-056。复用 T-053 的组帧、T-054 的解码、T-055 的模拟工作台及既有 MQTT 接收。核对固定通信 PDF 第 47 页（印 46）规定的接收方向、UDP/3334、HEVC、1080p60、无重传、8 字节大端 2/2/4 包头和 1400 字节整包上限；第 48、62 页核对 `RobotDynamicStatus` 服务器下行、最高 QoS 1、10 Hz、`optional uint32 current_health = 1`。零起点片号用于本机模拟源，8 帧在途上限及 250 ms 到期取自既有组帧器，缺片节奏是测试输入。[四份固定 PDF 的指纹](../../logs/consecutive-loss-sources.json) · [组帧资源与时限](../../libs/video/VideoFrameAssembler.h)
- **实现与手测**　[本机发送工具](../../simulator/tools/video_loss_demo.py)新增 `--consecutive-loss`，五秒红片后连续发 16 组各 12 个缺片帧，约八秒内在网页改血量。按一次回车发送五秒蓝片。运行 `.\simulator\scripts\check.ps1 -Runtime`，服务关闭时启动 Docker Desktop，再运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。启动 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json`，网页选红 3 并停止推流，客户端新会话五类订阅就绪后运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --consecutive-loss`。红帧过期后保留，血量仍更新，回车后同一窗口应显示蓝片。[分段读数和收尾步骤](../../simulator/scripts/README.md#手测本机录屏连续多帧缺片)
- **L1 独立契约**　以原始 3037 字节蓝片首帧及大端头独立计算保留分片 0、2 的头和负载，逐字节核对；每帧恰缺片 1。既有固定包头、帧号回绕、组帧到期及预算单测也通过。[独立检查入口](../../simulator/tools/check_video_datagrams.py) · [逐帧实收清单](../../logs/video-multiframe-loss-wire/manifest.json)
- **L2 模拟器单侧**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams --loss-series-report logs/video-multiframe-loss-wire/manifest.json`。192 个帧号从 65530 回绕到 185，独立实收 384 个包，单一回环源，无重复或额外报文。相邻组首包间隔 500.9–501.8 ms，发送器清单与实收一致。另从真正的手测命令输入一次回车并独立抓包，实收 1004 包，帧号 300–491 各漏片 1，492–791 为完整蓝片。既有网页和命令行发送器回归通过。[手测入口实际抓包](../../logs/consecutive-loss-cli.json)
- **L3 真实 Qt**　分别运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug --consecutive-loss` 和对应 Release。通过正常启动器和独立网页后端、Broker 验收。两次窗口均采到 8 帧同时在途、缓存 13,160 字节（16 片），等于在途帧数上限。缺片仍在发送时，网页同用的 Socket.IO 操作使血量由 321 变为 322，窗口保留过期红帧。组帧超时 128、超预算 64、冲突 0，末个完整红帧为 299，排空后在途、缓存、解码排队均为 0。完整蓝片恢复播放后血量更新为 323。两次共各收 1004 个包、组帧并解码 600 帧、输入丢弃 0。每次一次 MQTT 连接、五条 QoS 1 订阅、零业务发布。停止后清屏；临时 Qt 窗口、模拟器、Broker 和端口均回收，手测默认端口上已有的服务继续运行。[Debug 报告](../../logs/check-simulated-loss-20261118-194652-109360/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261118-194719-773367/summary.json) · [窗口逐段记录](../../logs/check-simulated-loss-20261118-194719-773367/window.jsonl) · [过期红帧](../../logs/check-simulated-loss-20261118-194719-773367/stale-red.png) · [恢复蓝帧](../../logs/check-simulated-loss-20261118-194719-773367/recovered-blue.png)
- **构建及复验**　`.\scripts\build.ps1 -Configuration Debug` 和 Release 构建通过。首次窗口检查在 Debug 链接结束前开始，启动器退出；等待构建完成后重跑。第一次直接运行系统 CTest 缺少 Qt/MinGW 运行库路径，测试进程无法加载依赖。按 `CMakeUserPresets.json` 将对应 Qt 与 MinGW 的 bin 加入本次终端 PATH，再用预设中 CMake 的 ctest 分别运行 `--test-dir build/local-debug --output-on-failure` 和对应 Release，两者均 9/9 通过。另重跑 Debug 原单帧缺片及等待解码起点窗口场景通过。此次新增能力在测试工具与手册中，客户端沿用原实现。[首次窗口启动记录](../../logs/check-simulated-loss-20261118-194340-605555/window-driver.log) · [首次 CTest](../../logs/consecutive-loss-ctest-initial.log) · [Debug 构建](../../logs/consecutive-loss-Debug-build.log) · [Release 构建](../../logs/consecutive-loss-Release-build.log) · [Debug CTest](../../logs/consecutive-loss-debug-ctest.log) · [Release CTest](../../logs/consecutive-loss-release-ctest.log) · [单帧回归](../../logs/check-simulated-loss-20261118-194543-661210/summary.json)
- **剩余和问题**　REQ-056 整项部分完成，下一小步见页首。L4 官方码流的片序、边界、恢复及机器人实机和目标机性能未验证。P-005 赛事限制、P-007 席位和图源授权沿用各自既有状态，本轮未改动 P-001/002/003 限定的接收处理，无新增 P 编号。更新 06、07 的下一步、08 的连续缺片验收、12 的命令和本页。[问题记录及视频样本边界](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)

- **版本**　手测工具、独立抓包检查、真实 Qt 验收及手册已提交。实查本地与 GitHub 的 `main` 均为 `7d01141934371b93d3389dfc5f7f7ba1b4f78812`，工作区干净。规划与原始运行证据按已有 Git 忽略规则保存在本机。交付前默认端口服务的 MQTT 握手和网页健康检查均通过。[本轮提交](https://github.com/zwz-2021/RM27_Client/commit/7d01141934371b93d3389dfc5f7f7ba1b4f78812) · [远端核对](../../logs/consecutive-loss-remote.json) · [服务检查](../../logs/consecutive-loss-runtime.log)

### 2026-11-18 本机录屏缺少解码起点时的提示与恢复

- **范围和依据**　REQ-056 / T-056 / AT-056，沿用 T-053 的本机组帧、T-054 的后台解码、T-055 的工作台。本轮核对四份固定 PDF 的 SHA-256，重读通信 PDF 第 47 页（印 46）的终端监听 UDP/3334、HEVC、1080p60、无重传、8 字节大端头与整包 1400 字节上限。第 48、62 页核对已有的服务器下行 `RobotDynamicStatus`、最高 QoS 1、10 Hz 和 `current_health` 第 1 字段。回环演示继续用现有模拟片号；等待状态属于录屏解码处理。[原页](../../logs/video-decode-start-basis/communication-p47.png) · [对应原文](../../logs/video-decode-start-basis/protocol-excerpts.txt) · [四份指纹](../../logs/video-decode-start-basis/sources.json)
- **改动和复现**　[解码工作线程](../../libs/video/HevcStreamDecoder.cpp)按本段首次产出像素更新状态。[工作台](../../apps/client/SimulationVideoDecode.cpp)保留上段过期画面，显示等待、失败和恢复。手测从项目根目录运行 `.\simulator\scripts\check.ps1 -Runtime`，如服务已停止，打开 Docker Desktop 后运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。运行 `.\scripts\run.ps1 -Configuration Debug -ConfigFile configs/infantry.example.json`。网页选择红 3、停止推流，新会话订阅就绪后，另开终端运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --wait-for-keyframe`。第一次回车只送普通蓝帧，旧红帧仍过期；第二次回车才出现蓝片。从零开始最终应组帧 895、解码 600、超时 1。[手测步骤和分段读数](../../simulator/scripts/README.md#手测缺少解码起点时的画面)
- **L1 独立样本**　截去蓝段的首个访问单元后，独立 FFmpeg 对 59 个普通帧输出 0 帧。紧接 60 帧完整蓝片后输出 60 帧，逐帧像素摘要与单独解完整蓝片一致。将普通输入延长到 236 帧再接 60 帧蓝片，FFmpeg 默认交付 60 帧却以 69 退出；流式路径调整错误比例选项后，同一输入仍交付 60 帧且正常结束。仅有普通帧时仍输出 0 帧并报错。[逐帧摘要](../../logs/video-decode-start-basis/independent-frames.json) · [错误比例对照](../../logs/video-decode-start-basis/error-rate.json)
- **L2 模拟器单侧**　`.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams` 通过，独立抓取比对 185 个包，包括 59 个普通帧及仅缺片号 1 的一帧。另实际运行上述交互命令并驱动两次回车，同一源端口发出 917 个包，最大 1400 字节。帧号 301–595 为 295 个普通蓝帧，596 为独立恢复起点，末帧号 895。网页和命令行的正常发送器也通过既有回归。[发送器检查](../../logs/check-keyframe-demo-20261118/datagrams.txt) · [手测入口抓包](../../logs/check-keyframe-demo-20261118/cli-summary.json)

- **L3 真实 Qt**　分别运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug` 和 Release。每个窗口从红片 240 帧开始，故意丢包后超时 1。新段送 236 普通帧，两次查看旧画面均为红色，等待期间保持已解码 240；排空时显示失败。再送 236 普通帧并无间隔接 240 完整蓝帧，工作台先回到等待，随后四个采样点均变蓝、恢复“正在播放”。最终两套均收到 970 包、组帧 952、解码 480，组帧缓存、解码排队和输入丢弃均为 0。网页控制的血量 321、322、323 均在 Broker 和同一窗口观察到，客户端保持一次连接、五条 QoS 1 订阅、零业务发布。停止后清屏，验收工具确认临时服务、客户端和测试端口已释放。[窗口检查](../../tests/check_simulated_video_loss.py) · [Debug 报告](../../logs/check-simulated-loss-20261118-190612-895619/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261118-190543-062198/summary.json) · [窗口状态记录](../../logs/check-simulated-loss-20261118-190543-062198/window.jsonl) · [等待时的红帧](../../logs/check-simulated-loss-20261118-190543-062198/waiting-red.png) · [恢复后的蓝帧](../../logs/check-simulated-loss-20261118-190543-062198/recovered-blue.png)
- **修复过程**　旧 Release 窗口等不到“等待可解码画面”的提示。初版可提示等待，上一段失败后的重试仍显示旧错误，已改为新段开始时清除当前错误并保留最近诊断。截图辅助脚本也遇到过无效截图区域：后续日志取得了最小化窗口的位置和尺寸，恢复窗口后的首张图又采到了标题栏。驱动现在只还原自己的测试窗、重新查询完整预览范围，并要求同一张截图的四处像素和边距全部符合预期。两套配置均重新完整运行通过。[旧版对照](../../logs/check-simulated-loss-20261118-185927-600569/summary.json) · [重试对照](../../logs/check-simulated-loss-20261118-190115-683395/summary.json) · [最小化的窗口尺寸](../../logs/check-simulated-loss-20261118-190302-679886/window-driver.log) · [过渡截图](../../logs/check-simulated-loss-20261118-190427-284420/capture.png)
- **构建与单测**　`.\scripts\build.ps1 -Configuration Debug` 和 Release 构建通过，各运行 `ctest --test-dir build/local-debug --output-on-failure` 或对应的 `local-release`，均为 9/9。流式解码单测覆盖无参考帧时的等待、失败后再次等待、同一进程内恢复以及已解像素与参考字节一致。已有队列预算、停止、进程失败、尾帧排空与离线解码回归通过。[Debug 构建](../../logs/video-decode-start-Debug-build.log) · [Debug CTest](../../logs/video-decode-start-Debug-ctest.log) · [Release 构建](../../logs/video-decode-start-Release-build.log) · [Release CTest](../../logs/video-decode-start-Release-ctest.log)
- **正常录屏回归**　Debug 运行 `tests/check_simulated_video_display.py` 和 `tests/check_simulated_video_decode.py`，换片、停止重开、过期和 12 帧完整像素顺序通过。Release 运行 `tests/check_simulated_video_pacing.py`，1080p60 录屏播放到第二圈，39,745 包、3,822 帧收齐并解码。发包与窗口交付最长间隔分别为 76.859 ms、80.6241 ms，均无超过 100 ms 的样本。截图驱动也用独立的最小化窗口核对了恢复尺寸和四点颜色。[画面回归](../../logs/check-simulated-display-20261118-190641-538211/summary.json) · [像素回归](../../logs/check-simulated-decode-20261118-190652-203271/summary.json) · [整段节奏](../../logs/check-simulated-pacing-20261118-190701-094600/summary.json) · [最小化还原](../../logs/check-keyframe-demo-20261118/restored-fixture.json)
- **L4 与问题**　官方码流的片序、边界、恢复起点及设备、机器人、目标机表现仍未验证。REQ-056 保持部分完成，下轮做连续多帧缺片。本轮无新增 P 编号；P-005 的赛事效果与 P-007 的席位授权仍按原记录处理，P-001、P-002、P-003 的例外均未用于视频输入。同步更新 06 下一步、07 切片、08 验收场景、11 解码状态、12 手测入口和本页。[问题记录及样本边界](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)
- **手测入口与收尾**　最终再次用两个独立的临时 UDP 端口驱动命令行工具，原模式收到 622 包、600 个完整帧；新模式收到 917 包、895 个完整帧。两次均只缺帧号 300 的片号 1，退出码均为 0。检查结束后没有验收客户端进程，原模拟器实例仍在 8000、MQTT 在 3333，就绪且网页当前选红 3，可直接用于手测。[两种命令实测](../../logs/video-decode-start-basis/final-cli.json) · [服务核对](../../logs/video-decode-start-basis/cleanup.json)
- **版本**　实现、模拟演示、测试和手测指南已提交到本地 `main` 并推送。首次推送无响应；以单次 HTTP/1.1 设置重试成功，直接读取 GitHub 的 `main` 核对完整提交号，工作树干净。规划和详细运行证据依仓库已有忽略规则保存在本机。[提交 8ddcb68](https://github.com/zwz-2021/RM27_Client/commit/8ddcb68ba17bd5083a3e61c9d0592aad4df1fd6d) · [远端核对](../../logs/video-decode-start-basis/remote-main.json)

### 2026-11-18 本机录屏丢片后工作台恢复，MQTT 继续接收

- **范围**　REQ-056 / T-056 / AT-056。本轮复用 T-053 的缺片超时清理、T-054 的后台解码、T-055 的真实画面检查和已有五类 MQTT 接收。新增可手动暂停的本机回环演示和同会话自动验收。此前的“组帧超时”与“正常停流后恢复”来自不同用例，这次在一个窗口中验证了两者和同期的新血量。
- **实现与依据**　[演示工具](../../simulator/tools/video_loss_demo.py)调用模拟器原有的[分片发送函数](../../simulator/server/video_datagrams.py)。对指定的一帧先暂存正常的分片，再跳过片号 1，将其余分片按原字节从同一套接字发出。正常录屏和客户端沿用原实现。核对固定四份 PDF 的指纹，重读通信第 2 章 PDF 47（印 46）的监听方向、UDP/3334、HEVC、1080p60、8 字节大端头和整包最多 1400 字节、无重传。PDF 48、62 的下行动态状态及 `current_health` 继续用于核对视频静默期间的 MQTT 更新。模拟片号零起点沿用现有本机约定。组帧等待 250 ms、画面时效约 1 秒以及演示的停顿都是工程设置。[通信原页](../../logs/video-loss-protocol-20261118/page47.png) · [指纹和原文](../../logs/video-loss-protocol-20261118/basis.json) · [MQTT 对应页](../../logs/video-loss-protocol-20261118/mqtt-reference.txt)
- **启动和预期**　从仓库根目录用 `.\simulator\scripts\check.ps1 -Runtime` 检查已有服务。已就绪时直接用网页，服务关闭时打开 Docker Desktop 并运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。另开 PowerShell 运行 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json`。从零开始的步兵模拟会话中，网页停止推流，第三个终端运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo`。红片播放五秒后，核对红色末帧标为过期、累计完整帧 300、超时 1、缓存为 0。从网页更新血量，再回到终端按回车，应看到蓝色，发完后累计完整及解码帧均为 600。[完整手测步骤](../../simulator/scripts/README.md#手测本机录屏丢一片并恢复)
- **L1 独立检查**　Debug、Release 均用 `.\scripts\build.ps1 -Configuration <Debug 或 Release>` 构建通过，各自全部 9 项 CTest 通过，涵盖组帧期限、相同帧号迟到片、UDP 无后续流量时的超时、解码队列和停止会话时的待显示帧。用独立的头字节、源片负载和 NAL 类型核对了本轮合成样本。[Debug 构建](../../logs/video-loss-Debug-build.log) · [Debug CTest](../../logs/video-loss-Debug-ctest.log) · [Release 构建](../../logs/video-loss-Release-build.log) · [Release CTest](../../logs/video-loss-Release-ctest.log)
- **L2 模拟器与手测工具**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams`，正常命令行与网页发送器回归通过。独立回环收包逐个比对了 126 个数据报，同一发送端送出红蓝各 60 个完整帧，中间的 3037 字节帧共三片，仅片号 1 缺失。两段首帧均有 VPS/SPS/PPS 与 IDR。另运行交互命令，独立收到 622 包、600 个完整帧。手测时即使提前按回车，实测仍有 2.001 秒静默；在等待回车时关闭输入会退出并释放套接字。[发送器与字节结果](../../logs/video-loss-final-datagrams.log) · [手测命令及取消](../../logs/video-loss-manual-cli-final-20261118.json)
- **L3 真实 Qt**　运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug` 及 Release，两次使用独立模拟器、Broker 和正常 Qt 窗口。每次共收到 498 包。红片 240 帧后，帧号 240 漏片，最近完整帧仍为 239，组帧超时 1，在途 0 帧、缓存 0 字节、0 片。同一窗口四个采样点在静默时均保持红色，提示“画面已过期”。送入帧号 241 起的完整蓝片后，四点均变蓝，提示“正在播放”。最终完整帧及解码帧均为 480，输入丢弃 0、解码排队 0。通过网页同用的 Socket.IO 操作设置血量，Broker 报文与工作台均读到 321、322、323，其中 322 到达时画面仍过期。全程一个客户端连接、五条 QoS 1 订阅、零业务发布。停止后清屏，临时窗口、发送器、Broker 和网页服务均已回收。既有服务在 3333/8000 上健康，核对时网页选中红 1，手测前需切为红 3。[现有服务状态](../../logs/video-loss-existing-services.json)[自动检查](../../tests/check_simulated_video_loss.py) · [Debug 报告](../../logs/check-simulated-loss-20261118-184338-137833/summary.json) · [Release 报告](../../logs/check-simulated-loss-20261118-184357-148648/summary.json) · [窗口记录](../../logs/check-simulated-loss-20261118-184357-148648/window.jsonl) · [过期画面](../../logs/check-simulated-loss-20261118-184357-148648/stale-red.png) · [恢复画面](../../logs/check-simulated-loss-20261118-184357-148648/recovered-blue.png)
- **剩余和问题**　REQ-056 整项部分完成。下一步复用这里的本机入口检查先来普通帧、后到可解码起点的情况。持续丢片和连续负载另验。L4 的官方片序与码流、设备、机器人及目标机性能未验证。本轮未新增 P 编号，P-001/002/003 的用户约定未作修改，P-005 赛事限制、P-007 官方席位及图源保持原验证范围。同步更新 06 下一步、07 切片依赖、08 验收、12 复现入口和本页。[问题记录及样本边界](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)

- **整段录屏回归与修正**　初版尝试把正常发送器的分片循环抽成公共迭代器。用同一 Release 客户端运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_pacing.py --configuration Release`，首次全收全解，但出现 3 次超过 100 ms 的画面交付间隔，最长 294.82 ms。复测初版时有 1 次发送间隔及 1 次画面间隔超限。对照采用原发送函数的运行通过。最终把故障注入限定在演示工具内，正常发送器与提交 `1a55306` 字节相同。最终版本整段至第二圈收齐 39,745 个数据报、完整组帧并解码 3,822 帧，超时 0，最大发送间隔 67.46 ms，Qt 最长交付间隔 66.61 ms，两处超过 100 ms 的次数均为 0。现有汇总只能定位到画面交付间隔，早先长间隔的具体原因仍不确定。[首次失败](../../logs/check-simulated-pacing-20261118-183610-388281/summary.json) · [初版复测](../../logs/check-simulated-pacing-20261118-184059-270151/summary.json) · [原函数对照](../../logs/check-simulated-pacing-20261118-183949-955039/summary.json) · [最终版本整片](../../logs/check-simulated-pacing-20261118-184223-730013/summary.json)

- **版本**　手测工具、独立字节检查、Qt 自动验收和手测指南已提交并推送到 `main`。重新查询远端后，完整提交号与本地一致，Git 工作区干净。规划和运行证据按仓库已有忽略规则保存在本机。[提交 48260cd](https://github.com/zwz-2021/RM27_Client/commit/48260cd30b3b3e98ebeeb2467d228cb9f5eb10bb) · [远端核对](../../logs/video-loss-remote-main.json)

### 2026-11-18 修复本机录屏的大帧缺片与播放停顿

- **范围与原始依据**　根据用户反馈修复 REQ/T/AT-052、053、055 在同一条步兵模拟录屏链路上的回归。原程序用相同录屏重放时复现过 13 次组帧超时；独立记录的发送节奏有 62 次相邻帧间隔超过 100 ms，最长约 296 ms。通信第 2 章 PDF 47 定义的数据方向、H.265、1080p60、分片头、每包最多 1400 字节和无重传机制继续适用。[上轮原程序结果](../../logs/diagnose-video-timeouts-20261118-paired/stock/result.json) · [原发送时间](../../logs/diagnose-video-timeouts-20261118-source/summary.json) · [固定 PDF 指纹和原页](../../logs/video-pacing-rules.json)
- **接收端**　步兵模拟会话绑定可收回环报文的 UDP 端点后，读取系统接收缓冲大小，小于 2 MiB 时申请提高并读回结果。“运行信息”和绑定日志显示实际值，系统给出的缓冲较小时提示大帧可能缺片。继续使用原有的 250 ms 缺片期限、报文长度检查和有界组帧。关闭、重开会话时重新取得该套接字的实际值。[收包入口](../../libs/transport/UdpVideoReceiver.cpp)
- **发送端**　网页后端和命令行视频工具均按媒体自身时间播放。FFmpeg 及时刷新输出，Python 管道有数据即可读取。Annex B 提取器用字节查找定位起始码，保存上次扫描位置并兼顾跨块起始码，避免反复扫描数百 KiB 的大帧。用上轮发送端采下的 51,293,033 字节作输入，新的提取器按同样的 4 KiB 分块给出 3,762 个访问单元，边界和内容逐帧相同。前五帧的独立解析用时从约 397 ms 降到 0.73 ms。[录屏解析核对](../../logs/video-pacing-full-byte-check.json) · [同机解析对照](../../logs/video-pacing-parse-profile.json) · [共享提取器](../../simulator/server/hevc_annexb.py)
- **首次复验和修正**　首轮 Debug 工作台已收齐 38,849 包、解码 3,763 帧，但录屏循环接缝前仍有一次 146.025 ms 发送空档，Qt 同期最长交付间隔 145.367 ms。用含 B 帧的原片短循环对照 FFmpeg 输入解码线程后，两发送器将输入线程限制为 2。窗口验收延长至第二圈至少再播放 60 帧，把循环接缝计入统计。[首次未通过的检查](../../logs/check-simulated-pacing-20261118-174013-864706/summary.json) · [短循环线程对照](../../logs/video-pacing-loop-probe/run.log)
- **启动和预期**　已经运行的旧模拟器后端需关闭后重新启动。在根目录运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另开 PowerShell 运行 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json`。从网页选择 `demo-1080p60-hevc.mp4`，切换后开始推流。让录屏播完一圈并继续几秒。工作台应持续换帧，“运行信息”应显示实际缓冲和持续增长的完整帧、解码帧，超时计数保持 0。可在启动客户端时加 `-TraceSimulatedVideo`，停止会话后查看 `video.display_timing` 中截至最后一次输入的显示控件交付间隔。[手测步骤和自动检查命令](../../simulator/scripts/README.md#复测-1080p60-录屏的超时与卡顿)
- **L1 字节和接收队列**　独立样本覆盖三、四字节起始码跨块、一个 120,000 字节以上的 NAL、多切片、重置和末帧。Qt 在同一端口首次打开和重开时，均在发送完 146 个分片之后才读取，202,257 字节还原正确。真实缺片仍会触发组帧超时。[独立样本检查](../../simulator/tools/check_video_datagrams.py) · [突发收包检查](../../tests/UdpVideoCheck.cpp) · [Debug CTest](../../logs/video-pacing-Debug-ctest.log)
- **L2 模拟器**　运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams`，命令行发送器及网页使用的发送器均通过正常输出、坏文件、空输出、帧号回绕和资源清理相关检查。另用带不同内容标记的两个短管道，检查小帧在管道尚未关闭时送出，以及同一批第 1 帧送出后立刻停止再启动。网页发送器逐帧核对所属会话，丢弃旧批次中等待发送的帧。该用例 5 次通过，移除该检查后能复现旧帧。[两发送器结果](../../logs/video-pacing-senders.log) · [五次连续启停](../../logs/video-pacing-pipe-restart.log) · [移除守卫的对照](../../logs/video-pacing-pipe-without-guard.log)
- **L3 正常启动的 Qt 客户端**　分别运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_pacing.py --configuration Debug` 和 `--configuration Release`。网页使用的真实录屏发送器和两个 Qt 窗口依次使用独立回环端口。每次完整发送第一圈 3,762 帧和下一圈 60 帧，最大帧 223,306 字节，系统缓冲均读回 2,097,152 字节。每次成功发送的 39,745 个包全部收到，完整组帧及解码均为 3,822 帧，超时、输入丢弃和解码报错均为 0。Debug 最大发送空档 91.834 ms，最大界面交付间隔 75.2924 ms。Release 分别为 70.189 ms、69.6831 ms。两次各统计 3,818 个新画面交付间隔，超过 100 ms 的次数均为 0。窗口截图确认工作台显示录屏，停流后观察到过期状态。测试窗口正常退出，临时端口已释放。[Debug 整片报告](../../logs/check-simulated-pacing-20261118-175004-406175/summary.json) · [Release 整片报告](../../logs/check-simulated-pacing-20261118-175113-568085/summary.json) · [运行中的画面](../../logs/check-simulated-pacing-20261118-175113-568085/playing.png)
- **构建及已有回归**　`scripts/build.ps1 -Configuration Debug` 和 `-Configuration Release` 均构建成功。两个配置各通过全部 9 项 CTest。另以 Debug 窗口运行 `tests/check_udp_receive.py`、`tests/check_simulated_video_decode.py`、`tests/check_simulated_video_display.py`，验证真缺片超时、重新绑定、12 个有限输入帧的像素和顺序，以及切换录屏、末帧过期、恢复和停止清屏。[Debug 构建](../../logs/video-pacing-Debug-build.log) · [Release 构建](../../logs/video-pacing-Release-build.log) · [Release CTest](../../logs/video-pacing-Release-ctest.log) · [UDP 回归](../../logs/check-udp-20261118-175347-889651/summary.json) · [解码回归](../../logs/check-simulated-decode-20261118-175328-472918/summary.json) · [窗口回归](../../logs/check-simulated-display-20261118-175337-822941/summary.json)
- **L4、问题及后续**　以上性能数据来自本机录屏到 Qt 显示控件，物理屏幕刷新、官方设备、机器人实机和目标机长期负载尚未验证。原现场七帧没有逐片抓包记录。无新增 P 编号，P-001/002/003 的约定未涉及，P-005 和 P-007 的现场条件仍待验证。更新 08 的本机回归、11 的实现说明、12 的启动复测和本页。下一步仍为页首 T-056，故意遗漏一片并暂停，再发送另一段已知画面，验证同一窗口提示过期及恢复。[问题记录](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)

- **版本**　修复、回归脚本与手测说明已提交到本地及远端 `main`。重新查询远端分支，提交均为 `1a55306`。规划和运行日志依仓库现有忽略规则保存在本机。[Git 提交](https://github.com/zwz-2021/RM27_Client/commit/1a55306a19b821aecffb81bb815f928e17720ada) · [远端分支核对](../../logs/video-pacing-remote-main.json)

### 2026-11-18 诊断本机录屏的 7 帧组帧超时和播放停顿

本轮按用户反馈，仅诊断 T-052/053/055/056 相关现象。生产代码、配置和需求状态无改动。

- **现场**　原窗口连接本机 UDP/3334，源端口 62480。最后一轮客户端于 16:54:45 在推流中途启动，网页于 16:55:22 停流。截图显示有效包 21,528、完整帧 2,142、组帧超时 7、解码输入丢弃 0，并有 HEVC 缺参考帧诊断。最后收到帧 27463 的第 85 片（该帧共 86 片），最后组完整的是 27462。发送器按片号顺序调用 `sendto`。现场未保存逐片轨迹，无法事后给七帧逐一列出所缺片号。完整帧和解码帧的差额也不能视作 UDP 丢帧数。[原截图](../../logs/diagnose-video-timeouts-20261118-paired/reported.png) · [现场会话摘录](../../logs/diagnose-video-timeouts-20261118-paired/original-session.txt)
- **发送端**　取现场同一文件 `demo-1080p60-hevc.mp4`，用网页后端真实发送器推送一段 3,762 帧的录屏。38,820 个分片全部发送成功，独立接收器收齐，每帧 SHA-256 与发送前一致，整段严格解码 3,762 帧且无错误。单帧所有分片最长 5.073 ms 发完；相邻帧之间却有 62 次静默超过 100 ms，最长 295.975 ms。帧间空档不计入下一帧从首片开始的 250 ms 组帧期限。[发包、收包与逐帧核对](../../logs/diagnose-video-timeouts-20261118-source/summary.json) · [码流严格解码](../../logs/diagnose-video-timeouts-20261118-source/strict-decode.json)
- **接收端对照**　将上述相同的帧字节和帧间节奏，依次送入隔离端口上的 Qt 诊断副本，在读取数据报时记录帧号与片号。套接字默认接收缓冲实测为 65,536 字节。38,820 包中有 98 包未读到，4 帧只收齐一部分而超时，另有 2 帧整帧未读到。典型帧 15 在 0.878 ms 内发完 90 片，Qt 只读到前 47 片。保留同一程序与数据，仅将诊断副本的缓冲设为 2 MiB，再测收齐 38,820 包，组帧及解码均为 3,762，超时 0，HEVC 缺参考帧错误消失。说明大帧集中发送时，接收队列容不下未及时读出的分片。该缓冲值只作诊断变量。[对照与缺片清单](../../logs/diagnose-video-timeouts-20261118-paired/comparison.json)
- **播放节奏对照**　保持 2 MiB 接收缓冲，两次均无缺片。复现发送器原节奏时，持续推流期间 Qt 交给显示控件的新帧有 67 次间隔超过 100 ms，最长 261 ms。只改为每秒均匀发送 60 帧，超过 100 ms 的次数降为 0，最长 37 ms。计时以 GUI 向视频控件交付为止，剔除了停流后的解码收尾。发送节奏本身即可造成可感知的停顿，缺少 HEVC 参考帧还可能进一步拖延更新。[原节奏](../../logs/diagnose-video-timeouts-20261118-paired/large/result.json) · [均匀发送](../../logs/diagnose-video-timeouts-20261118-paired/even/result.json) · [仅推流期间的间隔统计](../../logs/diagnose-video-timeouts-20261118-paired/comparison.json)
- **原程序复核**　同一批数据按原节奏送入仓库现有 Debug 可执行文件。实际收到 38,507 包，完整 3,739 帧、超时 13 帧、解码 3,577 帧，解码输入丢弃 0，再次出现缺参考帧。现场窗口稍后退出时写出的会话日志亦与原截图一致。[原程序独立复现](../../logs/diagnose-video-timeouts-20261118-paired/stock/result.json) · [现场会话摘要](../../logs/diagnose-video-timeouts-20261118-paired/incident-final.json)
- **结论与后续**　本机复现可将组帧超时定位到接收侧应对突发分片的能力，可将无丢包情况下的长停顿定位到模拟器送帧节奏。原七帧的逐包丢失点、用户每一次肉眼停顿的时间及物理屏幕刷新未经独立记录。本次不增加协议问题或 P 编号，不变更官方设备验证状态。后续 T-056 可用本次的两项指标分别回归。诊断副本和原始记录均在本机忽略目录，用户手测继续使用原客户端。

### 2026-11-18 步兵模拟工作台显示本机录屏

- **范围与依据**　REQ-055 / T-055 / AT-055。开工时本地与远端 `main` 均为 `3ecc4e9`，工作树干净。复核上轮代码及像素日志，11-17 的证据来自解码回调，这一轮从窗口直接取图验收。固定四份 PDF 的指纹与 01 一致。通信第 2 章 PDF 47（印 46）定义接收方向、H.265、1920×1080、60 帧/秒和 UDP 格式。比赛规则 §3.3.1、§4.5.3 及制作规范 S46/S49 的屏幕与设备条件留现场验，参赛手册未增加本段接口要求。[原件指纹](../../logs/t055-fixed-sources.json)
- **工作台与会话**　只在步兵模拟配置加载录屏预览，沿用 T-053/054 的回环来源检查和后台解码。视频线程可替换一个待取帧，最多排入一个界面通知。Qt 主线程将最新的 Y/U/V 像素交给 `QVideoSink`，工作台按原比例显示。最近一次有效输入或解码输出任一满 1 秒，工作台在刷新时标出“画面已过期”。这是本地显示阈值。只有收到新像素才会恢复播放标记。端口绑定、读取或解码失败时有文字提示。停止先回收解码线程，再清除待取帧和屏幕画面。[帧交付](../../apps/client/SimulationVideoDecode.cpp) · [预览组件](../../apps/client/qml/components/SimulationVideoPreview.qml)
- **手动复现**　在仓库根目录构建 Debug，打开 Docker Desktop，运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，另开 PowerShell 运行 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json`。模拟器网页“图传控制”先选 `testdemo.mp4`、切换并开始推流；网页停止推流，等工作台标记过期，再切换到 `demo-1080p60-hevc.mp4` 并开始推流。工作台应出现另一段内容。客户端点“停止”应恢复空画布，停流后重开应等待输入。[完整手测与结束步骤](../../simulator/scripts/README.md)

| 验证层级 | 本轮实际检查 |
| --- | --- |
| L1 独立像素与状态 | `simulation_frame_delivery` 暂缓 GUI 交付，让后台解完 3 种已知亮度的帧。只产生 1 次界面唤醒，显示端只收到末帧，全部亮度字节等于 224。另一次在唤醒前停止并重开，显示端收到的旧帧数为 0。[测试源及样本](../../tests/SimulationFrameDeliveryCheck.cpp) · [Debug CTest](../../logs/t055-debug-final-ctest.log) |
| L2 模拟器单侧 | 运行 `python -m simulator.tools.check_video_datagrams`，网页后端与独立发送器通过坏文件、正常发送、真实回环分片、1400 字节上限、回绕及清理检查。[实际报文记录](../../logs/t055-senders.log) |
| L3 真实 Qt 工作台 | Debug 产品窗口用两段 1920×1080、60 fps 合成输入比对四个象限的颜色与留边。先后看到了同一段中的变色、切页返回后的当前画面、带过期提示的末帧，以及换片后的不同内容。推流中停会话、无新输入重开后，四个采样点均回到原底色。两次 MQTT 会话各订阅五类消息，业务发布为 0。颜色比对允许转码与显示转换的偏差。另跑解码回归，有限短片的 12 帧顺序及摘要均匹配；端口占用时工作台报错，MQTT 仍就绪，释放后重开恢复等待画面。[窗口像素与截图索引](../../logs/check-simulated-display-20261118-153820-035956/summary.json) · [过期画面](../../logs/check-simulated-display-20261118-153820-035956/stale.png) · [解码回归](../../logs/check-simulated-decode-20261118-153935-319156/summary.json) · [端口异常回归](../../logs/check-udp-20261118-154027-832029/summary.json) |
| L3 完整网页服务至 Release 窗口 | 默认 Docker 引擎和监听服务当时未启动。另起隔离的本机 Broker 和正常模拟器 HTTP 服务，经网页使用的 Socket.IO 接口切换 640×360 测试图和 1920×1080 录屏。Release 客户端截图确认两段内容不同、停流过期、停止后清空，五类 MQTT 消息均收到，业务发布为 0。窗口、模拟器、Broker 及端口均已回收。[网页指令和窗口联测](../../logs/check-display-web-20261118-154253-813673/summary.json) · [默认服务探测](../../logs/t055-simulator-runtime.log) |
| L4 官方设备和实机 | 未验证。官方源的片号起点、帧与码流边界仍缺样本。目标机长期帧率和延迟、赛事事件期间的实际画面、重装 HDMI 均未验。 |

自动复现使用项目模拟器虚拟环境，在可交互的 Windows 桌面运行。Debug 和 Release 构建均通过，各自的 CTest 均为 9/9。[Debug 构建](../../logs/t055-debug-final-build.log) · [Release 构建](../../logs/t055-release-build.log) · [Release 新测试目标](../../logs/t055-release-test-build.log) · [Release CTest](../../logs/t055-release-final-ctest.log)

```powershell
.\scripts\build.ps1 -Configuration Debug
.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_display.py --configuration Debug
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_decode.py --configuration Debug
.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Debug
```

- **规划与问题**　更新 06 的下一步、08 的本地验收、11 的显示通道、12 的启动方法及本页。协议和席位权限沿用现有约束。P-005 的赛事限制及 P-007 的官方席位/图源仍需分别验证，未新增问题，P-001/002/003 未涉及。[问题记录与视频实机样本](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)。下一小步见本页顶部 T-056。

- **版本**　[59b3f71](https://github.com/zwz-2021/RM27_Client/commit/59b3f71d97e1dd35a177fe52749a9fbd47e44d78) 已提交并推送到 `main`。[远端读取结果](../../logs/t055-remote-main.json)与本地提交完整哈希一致。源码、自动检查和手测指南已同步至远端。按仓库现有忽略规则，规划、运行日志和截图在本机保留。

### 2026-11-17 本机模拟录屏经 UDP 进入步兵客户端后台解码

- **范围及前置**　REQ-054 / T-054 / AT-054 的第四段。复核上轮离线像素、Qt 组帧日志及源码，开工时本地与远端 `main` 均为 `029cef5`。复用 T-053 的本机回环组帧、现有 FFmpeg、离线像素接口和两种模拟器发送入口。
- **依据**　[固定四份 PDF 的指纹](../../logs/t054-loopback-fixed-sources.json)与 01 一致。通信第 2 章 PDF 第 47 页（印 46）给出 HEVC、1920×1080、60 帧/秒、UDP/3334、大端 8 字节头、整包最多 1400 字节及无重传。模拟器的零起点和 Annex B 访问单元只用于本机回环。比赛规则 §3.3.1（PDF 29）及制作规范 S46、S49（PDF 18–19）对应有线接入和现场验收，参赛手册未增加本段的接口条件。
- **实际改动**　[组帧信号](../../libs/transport/UdpVideoReceiver.h)携带来源地址、端口和字节。[后台解码器](../../libs/video/HevcStreamDecoder.cpp)以单帧 2 MiB、最多排队 32 帧且合计 4 MiB 限制输入，另最多一个单元写入 FFmpeg。输入写尽后静默约 1 秒则排出末帧，收尾连续 5 秒无交付进展会报错并回收子进程。[客户端接线](../../apps/client/SimulationVideoDecode.cpp)避免混合活动发送端，按会话回收线程和清除采样。运行信息显示尺寸、计数、丢弃和错误。可选的 `-TraceSimulatedVideo` 在停止时把前 32 帧的序号、尺寸和 SHA-256 写入本机日志。正常运行只显示计数及尺寸。
- **复核中修正**　旧个人配置可能没有席位。若只按进程启动时的席位创建解码器，从“未指定”保存为步兵后会漏接。改为模拟模式准备接线，实际绑定仍随当前步兵会话；已在同一个产品窗口验证保存后开始出帧。另补验缺少 FFmpeg 后收到的输入计入丢弃、收尾卡住能超时、坏段后的新像素与新的诊断状态。
- **手测**　仓库根目录运行 `.\simulator\scripts\check.ps1 -Runtime`；服务尚未启动时打开 Docker Desktop 后运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。若旧客户端占用 3334，先在该窗口点“停止”。运行 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json`，客户端打开“运行信息”。在模拟器网页选择 `demo-1080p60-hevc.mp4`，切换后开始推流。应看到已解码帧数增长和 1920×1080，停止推流后尾帧排出、队列归零；停止并重开客户端数据源后等待新片。新机器先按[手测指南](../../simulator/scripts/README.md)构建。自动复现命令如下。

```powershell
.\scripts\build.ps1 -Configuration Debug
.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_decode.py --configuration Debug
```

| 验证层级 | 实际检查与证据 |
| --- | --- |
| L1 独立字节、像素及状态 | 固定白色 32×32 样本的全部 Y/U/V 字节匹配。覆盖队列帧数和字节上限、单元过大、消费者持帧时取消、坏段/重开、缺少 FFmpeg 和收尾超时。[专项明细](../../logs/t054-loopback-decoder-status-unit.log)。[Debug 构建](../../logs/t054-loopback-debug-build-final.log)和 [CTest 8/8](../../logs/t054-loopback-debug-ctest-final.log)通过。 |
| L2 模拟器单侧 | 网页后端发送器和独立工具的固定线样本、坏文件、空输出、最大 1400 字节及正常收尾通过。[双发送器检查](../../logs/t054-loopback-senders.log)。两份不同色度的 1080p60 短片经实际发送器输出，独立回环抓取、重组并核对，24/24 帧与编码前的整帧像素一致。[像素对照](../../logs/check-simulated-decode-sender-20261117-213051-565193/summary.json)。既有本机服务 MQTT 握手、HTTP 健康检查均通过。[健康检查](../../logs/t054-loopback-services.log) |
| L3 真实 Qt 窗口 | 使用正常启动脚本和临时端口，窗口从“未指定”保存为步兵后，网页后端持续推流。首 32 帧像素按顺序匹配，同时到达的另一来源 12 帧单独计为忽略。在推流中停止客户端、重开清零并关闭检查用 MQTT 后，另一短片的 12/12 帧（含末帧）依次匹配，队列回零。三次 MQTT 连接均无业务发布。[窗口回归](../../logs/check-simulated-decode-20261117-214048-323467/summary.json) · [界面读数](../../logs/check-simulated-decode-20261117-214048-323467/window.jsonl)。已有 UDP 窗口回归的异常包、端口冲突、组帧与停止重开也通过。[UDP 回归](../../logs/check-udp-20261117-213442-502210/summary.json) |
| L3 现有录屏手测 | 另按普通入口，用网页后端发送本机 `demo-1080p60-hevc.mp4` 的一段。实测 4144 个有效包，组帧 373、解码 373，尺寸 1920×1080；停流后队列为零，组帧丢弃和输入丢弃均为零。[录屏结果](../../logs/check-demo-simulated-decode-20261117-214100-859180/summary.json)。检查用窗口、端口、编码器和 Broker 均已释放。原有 Release 窗口及服务保留，本轮可直接手测的新版是 Debug。 |
| L4 官方设备和机器人 | 未验证。官方源首片号、访问单元边界、真实设备兼容性和现场性能仍需有来源的样本与设备。 |

- **共享解码代码回归**　运行 `python tests/check_hevc_decode.py --configuration Debug --long-1080p`。离线 1008 帧全尺寸长测逐帧匹配，含 B 帧短片排出末帧、同文件损坏后恢复、停开持帧及 1201 帧小尺寸测试均通过。[离线回归结果](../../logs/check-hevc-20261117-214247-926159/summary.json)
- **问题与规划**　[09 视频实机样本](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)补记了模拟源的收尾依据。P-007 的现场身份权限未验证，本轮无新增 P 编号，P-001/002/003 未涉及。更新 03 映射、06 下一步、07 切片依赖、08 验收、09 样本边界、11 架构、12 启动与本页。REQ-054 保持部分完成；下一小步为页首 T-055 的本机模拟录屏显示。

- **版本**　[08ce331](https://github.com/zwz-2021/RM27_Client/commit/08ce331b6fe4d93dfbc1e66cd9c3c5e4e005d1c3) 已提交并推送，随后[直接读取远端 main 核对](../../logs/t054-loopback-remote-main.json)，与本地完整提交号一致。源码、测试和手测指南已入库。规划、详细证据和录屏遵循仓库原有忽略规则保存在本机。工作区保留原有的 `.gitignore`、`.vscode/settings.json` 修改。

### 2026-11-17 后台 HEVC 解码交付可保留的像素帧

- **范围**　REQ-054 / T-054 / AT-054 的第三段，从本地已知 HEVC 文件交付真实 YUV420p 像素。本地与远端起点为 `13c8466`。核对上轮 12 帧短片、损坏恢复日志和源码后，确认旧工具读取 FFmpeg 给出的哈希。此段依赖 Qt、FFmpeg 和独立像素样本。席位、MQTT、UDP、网页和业务规则无变更。
- **依据**　[四份本地 PDF 的 SHA-256](../../logs/t054-worker-fixed-sources.json) 均与 01 一致。通信第 2 章 PDF 第 47 页（印 46）定义 H.265/HEVC、1920×1080 和 60 帧/秒。YUV420p 输出、内部管道和帧所有权是本项目的工程选择。规则 §3.3.1（PDF 29）、制作规范 S46/S49（PDF 18–19）对应现场接入与测试。参赛手册未给本切片增加字段或动作。
- **实际改动**　[视频库解码器](../../libs/video/HevcFileDecoder.cpp)在独立工作线程管理 FFmpeg，读取像素后将完整帧按值传给调用方。回调可保存帧或请求停止。所有者等待回收后可重开，析构会停止并等待线程退出。[原命令行入口](../../apps/hevc-probe/main.cpp)现在用实际像素计算每帧摘要，在停止后重新读当前文件的首帧，并在打开下一文件后再次读出上一文件的首帧。
- **完整录屏发现的问题及修复**　初版短片检查通过，但全尺寸录屏经 QProcess 标准输出传像素时出现大量预读，工具内存增长到数 GiB，第 1000 帧后中断。[失败输出](../../logs/t054-worker-demo-frames.jsonl) · [进程采样](../../logs/t054-worker-demo-memory.log)。用独立 Python 消费同一 FFmpeg 输出得到全部 3762 帧、11,701,347,454 字节和退出码 0，确认输入完整。[独立管道对照](../../logs/t054-worker-demo-pythonpipe.json)。改用限当前用户的本机管道，读缓冲设为 256 KiB，调用方处理较慢时写端等待。最终正常入口输出全部 3762 帧，每帧尺寸、序号和摘要与历史完整参考一致。该次解码工具峰值工作集 19,869,696 字节，此数仅计工具进程。[全片复核](../../logs/t054-worker-demo-final-check.json)
- **启动和预期**　在仓库根目录运行以下命令。应看到 1008 帧全尺寸长测、后台回调、持帧和重开等通过提示。[手动读回两次首帧](../../libs/video/README.md#手动核对后台交付的像素帧)和[模拟器与客户端启动步骤](../../simulator/scripts/README.md)随程序维护。

```powershell
.\scripts\build.ps1 -Configuration Release -HevcProbe
python tests/check_hevc_decode.py --configuration Release --long-1080p
```

| 验证层级 | 本轮实际检查及证据 |
| --- | --- |
| L1 独立像素与状态 | 12 帧无损 1080p60（含 B 帧）、1201 帧 64×64、1008 帧全尺寸长片逐帧匹配编码前真值。单文件损坏后第 7 个输出对应第二段关键帧，后段 12 帧全部匹配。第 3 帧停下，再打开 64×64 单帧文件，从序号 1 重新开始，回读旧首帧仍是原来的 1080p 像素。[Release 长测汇总](../../logs/check-hevc-20261117-205901-496813/summary.json) · [手动入口输出](../../logs/t054-worker-final-manual.jsonl) |
| L1 启停和异常 | 新增 [CTest 生命周期用例](../../tests/HevcFileDecoderLifecycleCheck.cpp)，覆盖正交付像素时拒绝重复启动、所有者重复取消、重开、析构回收及销毁后读保留像素。缺文件后重开好文件得到 12 帧。路径中缺 FFmpeg 时返回 1、输出 0 帧并给出原因。[启动失败记录](../../logs/t054-worker-start-errors.json)。带中文、空格、括号和 `&` 的路径读满 12 帧。[路径实测](../../logs/t054-worker-unicode/events.jsonl) |
| L2 模拟器或服务 | 对既有服务运行 `.\simulator\scripts\check.ps1 -Runtime`，MQTT/3333 握手和 HTTP/8000 健康检查通过。健康接口返回红 3，MQTT 已连接。[服务检查](../../logs/t054-worker-simulator-health.log) |
| L3 真实 Qt 工作台 | 用 `.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Debug` 在隔离端口启动实际工作台、测试 Broker 与模拟发送器。实际 6 个 UDP 包重组为 4 帧，停止重开清空旧计数，步兵业务发布 0 次。临时窗口、发送器和 Broker 均已退出，端口已释放，原有 Release 窗口和模拟服务继续运行。本项回归到压缩帧收齐，窗口实时解码与画面尚待接入。[Qt 窗口复验](../../logs/check-udp-20261117-210114-100884/summary.json) |
| L4 官方设备和机器人 | 官方码流、现场权限、终端显示和设备性能仍未验证。需要带来源的官方码流及相应席位的现场设备。 |

- **构建与复核**　用既有预设完成 [Debug 完整构建](../../logs/t054-worker-debug-final-build.log) 和 [Release 受影响的解码与测试目标构建](../../logs/t054-worker-release-final-build.log)，保留原已运行的 Release 工作台。[Debug CTest](../../logs/t054-worker-debug-final-ctest.log) 和 [Release CTest](../../logs/t054-worker-release-final-ctest.log) 均 7/7。另在移除 FFmpeg 目录的运行 PATH 下，用 CMake 配置时发现的路径复验生命周期用例，通过。[独立 PATH 检查](../../logs/t054-worker-ctest-without-ffmpeg-path.log)
- **状态和规划**　REQ-054 仍为部分完成。同步 06 下一段、07 切片依赖、08 后台验收、11 模块和线程职责、12 手测入口及本页。无新增 P 编号。[09 视频实机样本边界](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)及 P-007 现场接入仍待验证，P-001/002/003 未涉及。下一小步见页首。
- **版本**　[029cef5](https://github.com/zwz-2021/RM27_Client/commit/029cef56856c75a25584a24fbf50586000783b49) 已在本地 `main` 快进并推送，直接查询远端确认提交号相同。[远端核对](../../logs/t054-worker-remote-main.json)。实现、回归和两份手测说明已入库。规划、详细日志及录屏按仓库原有忽略规则保留在本机。工作前已有的 `.gitignore`、`.vscode/settings.json` 改动留在工作区。

### 2026-11-17 离线 HEVC 同一文件损坏后恢复

- **范围与起点**　REQ-054 / T-054 / AT-054 的第二个离线切片。开工时本地和远端 `main` 均为 `8f171ad`。上一轮源码与证据相符，单独打开坏文件后可重开好文件，原工具的 `-xerror` 会让当前文件遇错即停。本轮只需既有 Qt Core 工具、FFmpeg 和已知像素，模拟器、网页、MQTT 和 UDP 协议均无改动。
- **依据**　四份固定 PDF 的 [SHA-256](../../logs/t054-recovery-fixed-sources.json) 与 01 一致。通信第 2 章 PDF 第 47 页（印 46）规定 HEVC、1920×1080、60 帧/秒。Annex B、测试片重复参数集和 IDR 的位置来自本地样本。规则 §3.3.1 PDF 第 29 页、制作规范 S46/S49 PDF 第 18–19 页涉及现场接入与测试。参赛手册未增加本离线步骤的字段或业务条件。
- **实际改动**　[文件解码工具](../../apps/hevc-probe/main.cpp)使用同一 FFmpeg 子进程继续读取损坏后的输入，保留严格解码设置、120 秒超时及最近 4096 字节标准错误。已输出帧且带诊断读到末尾时汇总为 `completed_with_errors`；致命错误或无法输出帧时为 `error`。按帧数停止时保留 `stopped` 及已收到的诊断。已检测到错误的调用退出码为 1。每次打开下一文件重新计数和收集诊断。
- **像素依据**　[回归脚本](../../tests/check_hevc_decode.py)用两个分别编码的 12 帧无损片段，检查两段像素摘要互不重复，且都自带 VPS/SPS/PPS 和 IDR。在第一段编码顺序第 7 个普通切片中截去 615 字节，保留随后所有切片，再接入第二段组成一个文件。对照组含仅在坏切片处结束的文件，以及保留 VPS/SPS 和全部切片、仅缺 PPS 的文件。
- **复现**　在仓库根目录运行下列命令。应看到 `PASS: same-stream recovery` 和第二段 12 帧全部匹配。本轮样本已保存在 [Release 证据目录](../../logs/check-hevc-20261117-203105-146859)。用 [手动复验步骤](../../libs/video/README.md#手动核对同一文件损坏后恢复)可直接打开有损坏的文件并观察错误。模拟器及工作台的启动、停止与观察入口见[本机联测指南](../../simulator/scripts/README.md)。

```powershell
.\scripts\build.ps1 -Configuration Release -HevcProbe
python tests/check_hevc_decode.py --configuration Release
```

| 验证层级 | 结果与证据 |
| --- | --- |
| L1 独立像素、状态与实际入口 | 单次打开共输出 18 帧。第 7 个输出是第二段首个关键帧，第 7–18 帧的序号、尺寸与像素全部匹配。尾部损坏对照保留 6 帧和错误，缺 PPS 得 0 帧和 PPS 诊断，紧随其后的好文件完整输出 12 帧、诊断清空。恢复后指定在输出第 8 帧停止，位置和诊断均正确，退出码 1。原有 B 帧排空、1201 帧长片和停止重开回归通过。[Release 汇总](../../logs/check-hevc-20261117-203105-146859/summary.json) · [恢复逐帧输出](../../logs/check-hevc-20261117-203105-146859/recovery.jsonl) |
| L1 正常启动脚本 | 通过 `scripts/run.ps1 -HevcFile` 单独打开有损坏的样本，实测退出码 1、18 帧、后段 12 帧独立真值匹配。完整录屏另行读满 3762 帧、诊断为空、退出码 0，尺寸、序号和像素摘要全部与上一轮录屏记录一致。[坏样本启动结果](../../logs/t054-recovery-launcher-check.json) · [完整录屏复核](../../logs/t054-recovery-demo-check.json) |
| L2 模拟器或服务 | 为手测运行 `.\simulator\scripts\check.ps1 -Runtime`，现有服务的 MQTT 握手（3333）和 HTTP 健康检查（8000）通过。损坏样本在本地文件内注入，本轮未启动推流。[服务检查](../../logs/t054-recovery-simulator-health.log) |
| L3 真实 Qt 工作台 | 此次解码走 Qt Core 命令行入口。产品窗口已有收包和组帧诊断，本轮未验窗口解码或播放。既有 Release 工作台继续运行。 |
| L4 官方设备与机器人 | 官方码流、参数集与关键帧行为、端到端延迟及设备性能均未验证。仍需带来源的官方码流和现场接入条件。 |

- **构建与复核**　用项目脚本完成 [Debug 完整构建](../../logs/t054-recovery-debug-build.log) 和 [Release 解码目标构建](../../logs/t054-recovery-release-build.log)。用本机预设的 Qt/MinGW 环境运行 `ctest --test-dir build/local-debug --output-on-failure` 及 Release 对应命令，两套均 6/6 通过。[Debug CTest](../../logs/t054-recovery-debug-ctest.log) · [Release CTest](../../logs/t054-recovery-release-ctest.log)。复核时增加“恢复后按帧数停止”的检查，使已见错误在此路径也保留非零退出码。本轮启动的解码器及工具均已退出。
- **规划和余项**　已同步 06 的当前优先任务、07 的切片依赖、08 的离线对照验收、12 的手测入口和本页。无新增 P 编号。沿用 [09 视频实机样本边界](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)，P-007 现场接入未验证。P-001/002/003 未涉及。REQ-054 仍为部分完成，下一小步见页首。
- **版本**　[13c8466](https://github.com/zwz-2021/RM27_Client/commit/13c84666aefa27813f701e34dfaba903dcfe42f3) 已快进到本地 `main` 并推送，随后直接查询远端，两个提交号一致。[远端核对](../../logs/t054-recovery-remote-main.json)。代码、回归脚本和两份手测说明随提交发布。规划与验收日志依仓库忽略规则保存在本机。工作前已有的 `.gitignore` 和 `.vscode/settings.json` 修改保留在工作区。

### 2026-11-16 准备模拟器和客户端的手动联测步骤

应用户要求整理[本机启动与验收步骤](../../simulator/scripts/README.md)，并在 [12 启动指南](12_Build_and_Run.md#7-视频文件上传与发送入口)加入入口。手测覆盖基础血量、T-052/053 的收包组帧和 T-054 的离线解码。准备期间运行 `.\simulator\scripts\check.ps1 -Runtime`，本机 3333 的 MQTT 握手与 8000 的 HTTP 健康检查均通过；健康接口返回 `mqttConnected=true`、`currentRobotId=3`。网页状态列出了整段录屏 MP4，当时推流已停止。已核实 Release 客户端、解码工具及两份录屏均在本机。窗口启动、网页发数和推流留给操作者按步骤执行。程序状态、P 编号及页首下一小步沿用上轮记录。

### 2026-11-16 本地 HEVC 软件解码与完整录屏验收

- **范围与依据**　实现 REQ-054 / T-054 / AT-054 的本地文件切片。开工时本地与远端 `main` 均为 `8214ae9`。已核对上轮窗口日志的 6 个包、4 个压缩帧和 T-053 代码。对照 01 的[四份固定 PDF 指纹](../../logs/t054-fixed-sources.json)，通信第 2 章 PDF 第 47 页（印 46）给出 H.265/HEVC、1920×1080、60 帧/秒。Annex B 是本轮样本的封装。规则 §3.3.1（PDF 29）和制作 S46/S49（PDF 18–19）的现场接入条件另验。本轮无 MQTT 消息、协议字段或席位权限变更。
- **实际入口**　[解码工具](../../apps/hevc-probe/main.cpp)通过 Qt Core 为每个本地文件启动 FFmpeg 软件解码，按显示顺序输出尺寸、序号和 YUV420p 像素的 SHA-256。读到文件末尾会排空延迟帧。指定帧数停止、数据损坏、缺依赖和超时均有结束状态。每个文件有独立进程和计数。输出画面最高 1920×1080，单文件最长处理时间 120 秒，两者均为工具的工程限制。[启动脚本](../../scripts/run.ps1)的 `-HevcFile` 可单独构建并运行该工具，支持工作台已打开时使用。
- **录屏**　用户提供的 `demo.mp4` 为 H.264、1918×1078、30 fps，时长 62.7 秒，共 1881 帧。用 FFmpeg 9.0.2 在右侧及底部各补 2 个像素、重复原帧至 60 fps，复制 AAC 音轨，生成[完整 HEVC MP4](../../simulator/resources/videos/demo-1080p60-hevc.mp4)，再无损取出[本地解码输入](../../simulator/resources/videos/demo-1080p60.hevc)。两份新文件均在本机媒体目录。原始媒体与转换结果的流信息、时长和 SHA-256 见[媒体核对](../../logs/t054-demo-media.json)。此录屏的原生采集频率为 30 fps。
- **手动复现**　在仓库根目录运行下列命令。头三帧的行内有 `index`、`width:1920`、`height:1080` 和 `sha256`，末行 `stopped`。整段末行应为 `completed`，计数 3762。没有本机录屏的开发者可使用第三条命令生成已知像素短片。启动及 MP4 取流步骤见 [12 的本地文件解码](12_Build_and_Run.md#本地-hevc-文件解码)。

```powershell
$clip = 'simulator/resources/videos/demo-1080p60.hevc'
.\scripts\run.ps1 -Configuration Release -HevcFile $clip -StopAfter 3
.\scripts\run.ps1 -Configuration Release -SkipBuild -HevcFile $clip | Select-Object -Last 1
python tests/check_hevc_decode.py --configuration Release
```

| 验证层级 | 实际过程、结果与证据 |
| --- | --- |
| L1 独立像素与解码 | [回归脚本](../../tests/check_hevc_decode.py)用编码前的像素计算真值。12 帧 1080p60 无损源含 B 帧，每帧尺寸、顺序和 SHA-256 全部匹配，包括最后一帧。截断切片、移除 VPS/SPS/PPS 分别报错，随后同一检查进程重开好文件均可读满。第 3 帧停止后打开单帧文件，得到新序号 1。另验 64×64 的 1201 帧，逐帧匹配至文件结束。[最终 Release 检查明细](../../logs/check-hevc-20261116-213809-626731/summary.json) |
| L1 用户完整录屏 | 通过正常启动脚本读到全部 3762 帧，序号连续，每帧尺寸正确。与独立运行同版本 FFmpeg 的参考输出逐帧核对一致，前 1000 帧也与原始像素管道计算的哈希匹配。录屏的参考解码与上行无损样本的独立像素真值分别留证。[整段输出核对](../../logs/t054-demo-check.json) · [逐帧输出](../../logs/t054-demo-frames.jsonl) |
| L2 模拟器或服务 | 本轮输入、输出均为本地文件和终端诊断，无须启动模拟器、Broker 或网页。既有 T-053 发送结果保留为历史证据。 |
| L3 真实 Qt 客户端 | 用正式启动脚本打开独立的 Qt 预览窗口并正常关闭，验证现有启动路径。[窗口退出记录](../../logs/t054-preview-final/result.json) · [预览会话日志](../../logs/t054-preview-final/client-20261116-133805-826-25288.jsonl)。本轮已验收的解码在独立命令行工具内。工作台实时解码、显示和现场帧率未验证。 |
| L4 官方设备与实机 | 未验证。官方码流样本、设备兼容、实际显示和目标机性能留现场验收。 |

- **发现与修复**　第一版跨进程传原始像素时，短片通过，整段录屏在第 1000 帧之后收到半帧并报错。[初次长片结果](../../logs/t054-demo-original-failure.jsonl)。改用 FFmpeg 在解码进程内对每个原始视频帧计算哈希，Qt 核对完整摘要、尺寸和像素字节数，整段复验通过。启动脚本复核时修正了未传递参数的问题，保留原有位置参数，[绑定检查](../../logs/t054-launcher-arguments.json)和实际窗口检查通过。CTest 使用配置时发现的 FFmpeg/ffprobe 路径，[移除两工具的运行 PATH 后单项复验通过](../../logs/t054-ctest-without-ffmpeg-path.log)。
- **构建与回收**　Debug 完整构建通过。Release 工作台在本轮开始前已由其他进程打开，常规全量构建命中 Windows 文件锁保护。本轮单独构建并运行 Release 解码目标，保留已有窗口。两套构建目录均跑完全部 6 项 CTest。[Debug 构建](../../logs/t054-debug-final-build.log) · [Release 目标构建及三帧停止](../../logs/t054-release-probe-build-and-stop.log) · [Debug CTest](../../logs/t054-debug-final-ctest.log) · [Release CTest](../../logs/t054-release-final-ctest.log)。本轮启动的 FFmpeg、解码工具和预览窗口均已退出。
- **问题与维护**　无新增 P 编号。沿用 [09 的视频样本边界](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)，P-007 现场接入未验证。P-001/002/003 未涉及。更新 06、07 的下一段，08 的本地验收，11 的组件职责，12 的启动命令和本页。REQ-054 全项为部分完成，下一步见页首。
- **版本**　程序、启动脚本、回归和简要用法已提交为 [a911be1](https://github.com/zwz-2021/RM27_Client/commit/a911be15c5defef684ef60edb0f9c93e3313532c)。本地 `main` 已快进并推送，[远端提交号](../../logs/t054-remote-main.log)与本地一致。规划、详细日志和视频依仓库忽略规则保存在本机。工作前已有的 `.gitignore` 和 `.vscode/settings.json` 修改仍在工作区。

### 2026-11-16 本机模拟视频的有界分片重组

- **范围与依据**　REQ/T/AT-053 的本机模拟源部分，依赖 T-052 的 UDP 接收器，补充 REQ-067 的组帧计数。开工时本地和远端 `main` 均为 `87ddf03`。上轮 Qt 收包日志与源码一致。四份固定 PDF 的[指纹复核](../../logs/t053-source-check.log)与 01 一致。通信第 2 章 PDF 第 47 页（印 46）给出包头、上限及无重传，未列片号起点。零起点来自[现用模拟器](../../simulator/server/video_datagrams.py)。规则 §3.3.1、制作规范 S46/S49 的有线接入和设备测试另验。该切片不使用 MQTT 业务字段。
- **实际改动**　[组帧器](../../libs/video/VideoFrameAssembler.cpp)按来源 IP、端口和帧号隔离数据，仅按实收片段占用缓存。倒序、相同重复片和 65535→0 都能还原原字节。完整头的长度矛盾、同片异值、无法满足声明的分片及资源超限有明确丢帧计数。[接收器](../../libs/transport/UdpVideoReceiver.cpp)在模拟会话仅对回环来源启用此路径，使用单调时钟按最早期限回收残帧。停止清理缓存、计数、来源及端口。[运行信息](../../apps/client/qml/pages/DiagnosticsPage.qml)显示完整帧、各种丢帧、在途帧及缓存。停止时 JSONL 写入组帧汇总。模拟器网页后端与命令行仍共用 T-052 的发送器。
- **工程预算**　单帧 2 MiB、4096 片，同时最多 8 帧、4 MiB 在途净数据、8192 个分片。收齐时输出缓冲最多另需 2 MiB。自收到首个片段起最多等待 250 ms，相同重复片不会延长等待。近期结束记录最多 256 个，最长保留 250 ms。上述数值用于本地软件资源控制。
- **启动与观察**　在仓库根目录运行 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`，进入“运行信息”。另开终端按 [12 的视频发送入口](12_Build_and_Run.md#启动-hevc-发送器)向 `127.0.0.1:3334` 发送测试视频。有效包和完整帧数会分别增长，最近完整帧显示编号、长度及来源。可用下表命令自动复现异常及恢复。

| 验证层级 | 实际结果与证据 |
| --- | --- |
| L1 独立契约、字节和状态 | [核心 QtTest](../../tests/VideoFrameAssemblerCheck.cpp)逐字节比较固定样本并校验同帧号不同来源、回绕、截止时刻、冲突、声明最大 u32、在途 8 帧、8192 片、4 MiB 达限及再增 1 字节后的回收。[UDP socket QtTest](../../tests/UdpVideoCheck.cpp)从真实回环套接字取最终交付字节，检查二进制零值、同帧号不同端口、缺片静默过期及同端口停启。 |
| L2 模拟器单侧 | `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams` 通过。手写包长 1400/9/9 匹配。用四帧 1080p60 源从网页后端发送器和命令行发送器分别实收首帧 3073 字节、三片，最大包均为 1400。坏文件、空编码输出、恢复及清理通过。[发送器实测](../../logs/t053-video-senders.log) |
| L3 Qt 产品窗口 | `.\simulator\.venv\Scripts\python.exe -X utf8 tests/check_udp_receive.py --configuration Release` 从正常启动脚本打开工作台。模拟器 6 包得到 4 个 HEVC 压缩帧。独立的 10 个包交付 2 帧（65535 号 6 字节、0 号 1 字节），重复与迟到各 1 片，超时、冲突、超出预算各丢 1 帧，最终在途与缓存均为 0。绑定失败时 MQTT 仍显示 HP 321，MQTT 中断时 UDP 继续工作；两次共 10 项 QoS 1 订阅，业务发布 0。会话重开后清零，测试端口和窗口已释放。[验收汇总](../../logs/check-udp-20261116-180326-411526/summary.json) · [窗口读数](../../logs/check-udp-20261116-180326-411526/window.jsonl) |
| L4 官方设备与机器人 | 未验证。需官方有线来源的原始 UDP 样本确认首片号及码流边界，现场接入条件见 P-007。官方模式本轮保留 T-052 包头诊断。 |

- **构建与复核**　分别运行 `.\scripts\build.ps1 -Configuration Debug` 和 `-Configuration Release`，随后对相应构建目录运行 `ctest --test-dir build/local-debug --output-on-failure` 或 Release 对应命令（使用本机预设的 Qt、MinGW 和 CTest 路径）。[Debug 构建](../../logs/t053-debug-final-build.log)及[CTest 5/5](../../logs/t053-debug-final-ctest.log)、[Release 构建](../../logs/t053-release-final-build.log)及[CTest 5/5](../../logs/t053-release-final-ctest.log)通过。第一次 Debug 检查与链接重叠，一项可执行文件未就绪；最终均在构建退出后完整重跑。复核时让收包器与组帧器共用包长常量，并以真实 socket 增验完整包头但没有净数据且帧长冲突的情形。[组帧明细](../../logs/t053-release-VideoFrameAssembler.txt)和[实际套接字明细](../../logs/t053-release-UdpVideo.txt)均通过。最终 Release 窗口复验见上表。
- **问题与剩余项**　[09 的视频实机样本记录](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)已补充模拟源的适用范围，无新增 P 编号。P-007 现场授权状态仍为未验证。P-001/002/003 的特殊处理未涉及。REQ-053 全项保留部分完成。T-054/055 的解码及画面、实际视频性能和现场设备验证另行开展。
- **规划维护**　更新 03 的 UDP 实现映射、06 和 07 的下一段、08 的分层验收、09 的现场样本边界、11 的视频模块与预算、12 的启动排查和本页。02/07/08 的历史审计状态保留。下一步见本页顶部。
- **版本**　程序和测试已提交为 [8214ae9](https://github.com/zwz-2021/RM27_Client/commit/8214ae9dc4faada10aeb17dc2d9538031ef6cb58)。本地 `main` 已快进并推送，通过 [git ls-remote](../../logs/t053-remote-main.log) 核对远端完整提交号一致。规划与测试日志按现有忽略规则保存在本机，工作区保留用户原有的 `.gitignore` 和 `.vscode/settings.json` 修改。

### 2026-11-15 步兵只读 UDP 收包与包头诊断

- **范围与依据**　完成 REQ/T/AT-052，复用 T-003 启停和 T-005 工具链，补上 REQ-067 的 UDP 计数。开工时本地和远端主线同为 `8e1f856`，上轮个人配置和 MQTT 的通过记录在本机，产品当时没有图传 UDP 接收器。核对四份固定 PDF 的 SHA-256 与 01 一致。通信第 2 章 PDF 第47页（印46）规定终端监听 UDP/3334、8 字节大端头、整包最多 1400。60 帧/秒是视频帧率，UDP 包数取决于分片。规则 §3.3.1 和制作规范 S49 的官方接入边界保留，现场单列。
- **客户端**　步兵只读会话开始时独占绑定 UDP 本地端点，MQTT 重连继续收 UDP。接收器在 Qt 事件线程每轮最多读 64 包，使用 1401 字节固定缓冲区，约每 100 毫秒合并一次读数通知。只保留计数、最近有效来源和包头，不按报文声明的整帧大小分配内存。地址、占用和接收故障通过运行信息和 JSONL 呈现。停止或退出会释放端口，重开清零。[接收器](../../libs/transport/UdpVideoReceiver.cpp) · [会话接线](../../apps/client/ClientApplication.cpp) · [运行信息](../../apps/client/qml/pages/DiagnosticsPage.qml)
- **发送端**　网页原先最高发送 1464 字节，独立工具可发到 1408。两入口现共用 [分片实现](../../simulator/server/video_datagrams.py)，按最多 1392 字节净数据分片，在线帧号按 16 位回绕。模拟源使用零起点片号；接收器按实收原值展示。
- **启动与预期**　在仓库根目录运行 `.\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile configs/infantry.example.json`，打开“运行信息”，默认应看到已绑定 `127.0.0.1:3334`。依 [启动指南](12_Build_and_Run.md#7-视频文件上传与发送入口) 发 HEVC 数据后，计数、来源和包头更新。只看 UDP 可不启动 Broker。视频尺寸和帧率随输入文件而定。

| 层级 | 实际检查与证据 |
| --- | --- |
| L1 构建、契约与状态 | [Debug 构建](../../logs/t052-debug-build.log)、[Release 构建](../../logs/t052-release-build.log)通过。CTest 在 [Debug](../../logs/t052-ctest-debug.log) 和 [Release](../../logs/t052-ctest-release.log) 各通过 4/4 项。[独立 QtTest](../../build/local-debug/udp-video-l1.txt)实测 0～7 字节（含空数据报）、1400、1401、16384 字节、大端原值、65535→0、绑定冲突、重复启停、旧包清理及连续 96 包。只有 8 字节头的报文按本地诊断计为空载；整帧长度小于该包净数据单列，均保留上个有效包。 |
| L2 模拟器单侧 | `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams`。[固定字节及两发送入口实际 UDP 抓取](../../logs/check-video-senders-20261115-152805.log)通过。固定包长 1400、9、9。另用 FFmpeg 生成四帧 1080p60 测试源，两入口首帧 3073 字节分三片，均实收最大包 1400。命令行收全四帧，网页后端发送器实测 65535→0→1。 |
| L3 真实 Qt + Broker + UDP | `.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Release` 通过。产品窗口绑定失败时 MQTT 仍显示红 3、HP321；解除占用后停止再启动，满包显示帧 65535、片 258、整帧 1056816 字节。四类错误总计 11 包。Broker 关闭后继续收帧号 0，再经模拟器实收 6 包。两次五条 QoS 1 订阅，业务发布 0。手动停止和关闭窗口后都可重绑端口。[真实窗口读数](../../logs/check-udp-20261115-153218-007341/window.jsonl) · [汇总](../../logs/check-udp-20261115-153218-007341/summary.json) · [产品日志](../../logs/check-udp-20261115-153218-007341/client-20261115-073219-004-30152.jsonl) |
| L3 原有个人配置 | `.\simulator\.venv\Scripts\python.exe tests/check_receiver_profile.py --configuration Release`，复验保存、身份切换、关闭重开和步兵零业务发布通过。[配置窗口检查](../../logs/check-profile-20261115-153231-723730/summary.json) |
| L2 真实模拟器网页 | 在独立 Edge 窗口操作“图传控制”。未选文件时提示选择，坏文件后“已停止”并显示 FFmpeg 原因；换回正常源后可再启动并清除提示。独立 UDP 捕获在坏源前后均为 51 包，恢复后为 102，单包最大 1400。手动停止后计数稳定。已释放本次 Web、UDP 和 Broker 端口。[浏览器实测](../../logs/check-video-web-20261115-153558-404/summary.json) · [页面读数](../../logs/check-video-web-20261115-153558-404/page.jsonl) |
| L4 官方设备及机器人 | 未验证。需要真实有线接口、官方码流样本与对应席位授权进行核对。本机未注入物理网卡拔除，未验视频性能。 |

- **复核与修复**　损坏的源文件曾让命令行报告发送完成、网页后端反复重启 FFmpeg。修复后，命令行明确返回失败，网页收到停止状态和原因。用真实坏文件和正常退出但零帧的受控进程分别验证，再用有效文件复验循环发送、手动停止和资源回收。[两发送入口复验](../../logs/check-video-send-20261115-153605.log) · [Socket.IO、HTTP 与模拟器冒烟](../../logs/check-video-smoke-20261115-153605.log) · [修复后 Qt 窗口复验](../../logs/check-udp-20261115-153643-183711/summary.json)。冒烟另记一次旧自动赛事演示的机器人位置数不符，来自 `state_manager.py` 的位置数量检查，可在后续模拟器迁移时单独复现。此项未计入图传验收。
- **问题与后续**　无新增 P 编号。[09 的视频实机样本与模拟器包长两行](09_Open_Questions.md#已有定义或仅缺验证不当成新协议冲突)区分已修代码偏差和待采集数据。P-001/002/003 各自的特殊处理本轮未触及；P-007 的现场权限仍未验证。下一项 T-053 的边界与可观察结果见本页顶部。
- **规划与版本**　同步更新 03、06、07、08、09、11、12 和本页，02、07、08 的历史审计状态保留。程序与检查入口提交为 [87ddf03](https://github.com/zwz-2021/RM27_Client/commit/87ddf032fb8513915771d1784a619f7347fcdfbc)。本地 `main` 已快进并推送，`git ls-remote` 核对远端完整提交号一致。规划和检查日志依已有 Git 忽略规则保存在本机，原有 `.gitignore` 和 `.vscode/settings.json` 修改保留在工作区。

### 2026-11-15 步兵个人接收配置保存与重开

- **本轮范围**　REQ/T/AT-002、058 的步兵只读切片，复验 AT-003/009/035 的停机清理、新连接身份、零业务发布。沿用已有的五类接收、静态身份匹配、模拟器和 Broker。开工时本地 `main` 位于 `f138724`，领先远端两个提交。上轮客户端和检查工具尚在工作树，下拉选择与写回当时确实缺失。[上轮最后一次单循环检查](../../logs/check-mqtt-20261115-095543/summary.json)的 19 个场景通过。上轮的快速关连接 PUBACK 等待另有历史记录。
- **依据**　固定通信 PDF 第 47–48、80–81 页规定按所连机器人 ID 建立 MQTT 连接、消息名作 Topic、五类下行的频率和最高 QoS 1、红蓝 ID 与保留位。本机配置和下拉列表共用红方 1、3–9 和蓝方对应 ID。复核比赛规则 §3.3.1、制作规范 S46/S49、参赛手册相关分工与现场条件。`seat` 及文件写入均为本地功能。P-002/003 按 09 指定范围复核 RM26 客户端、模拟器、两季附录与现用实现。五类契约、模拟器报文和网页选择已满足本轮依赖。
- **程序**　[配置层](../../libs/config/AppConfig.cpp)重新校验个人 JSON，在文件锁内比对打开时的内容摘要，通过 `QSaveFile` 原子替换，只更新 `seat` 和 `mqtt.robotId`。[组合根](../../apps/client/ClientApplication.cpp)在保存成功后同步接收器和会话。[工作台](../../apps/client/qml/pages/OverviewPage.qml)在停止时允许选择、保存，提示失败原因或下次连接身份。示例和资源只读，旧文件省略席位时维持原身份；缺少实收静态身份时相关读数保持空值。
- **启动与预期**　从仓库根目录按 [12 的个人配置步骤](12_Build_and_Run.md#4-客户端个人配置日志和路径规则)复制步兵示例，再用 `scripts/run.ps1 -Configuration Release -SkipBuild -ConfigFile configs/local-infantry.json` 打开。在工作台点“停止”，选蓝方 ID 103 并保存。点“启动数据源”或关闭后用同一配置打开，在模拟器网页也选蓝方 3 号。应看到本地步兵只读、连接 clientID 103，匹配的静态身份与随后收到的新血量才会出现。

| 验证范围 | 执行与证据 |
| --- | --- |
| 构建与 L1 离线 | 用户已有 Debug 客户端占用可执行文件，本轮用 `scripts/build.ps1 -Configuration Release` 在独立目录[完成构建](../../logs/t002-release-final-build.log)。[独立配置测试](../../tests/ConfigSaveCheck.cpp)覆盖旧格式、非身份设置、无效输入/文件、示例保护、陈旧版本、并发保存、真实 Windows 文件禁止替换和解除占用后重试。[Debug 配置测试](../../build/config-save-check.log)已通过。 |
| L1 独立协议与 L2 模拟器 | 从固定 PDF 比对五类消息的字段号、类型及限定符，[57 个字段一致](../../logs/t002-schema.json)。`scripts/check-basic-data.ps1 -Configuration Release -SkipBuild` 的 [CTest、Python/C++ 双向字节、12 台机器人静态负载及模拟器 10 项检查](../../logs/t002-basic.log)通过。 |
| L2 抓包与 L3 正常产品窗口 | `simulator/.venv/Scripts/python.exe tests/check_receiver_profile.py --configuration Release` 以两个真实进程打开同一个个人文件，通过 Windows 控件选择并保存。隔离 Broker 使用独立字节样本。[连接汇总](../../logs/check-profile-20261115-113034-840376/summary.json)依次为 3、3、103、103，每次五条 QoS 1 订阅，业务 PUBLISH 均为 0。[保存和重启](../../logs/check-profile-20261115-113034-840376/save-window.jsonl)中写入失败后原文件逐字节一致，仍以 3 收到 HP321；成功后同窗收到 103 的 HP322。[重开窗口](../../logs/check-profile-20261115-113034-840376/reopen-window.jsonl)先拒绝旧 3 号报文并保持空值，后显示匹配的 103 号与 HP322。 |
| L3 断线与停止时的编辑入口 | [同一产品窗口](../../logs/check-profile-20261115-113034-840376/reopen-window.jsonl)在 Broker 关闭后进入“等待重连”，身份与血量清空，机器人选择和保存均禁用；手动点停止后恢复编辑。两次正常窗口共回了 45 个 PUBACK，产品进程和检查端口已释放。 |
| L2/L3 真实模拟器、Qt 回归 | `scripts/check-mqtt-receive.ps1 -Configuration Release -SkipBuild -Cycles 100`，配置与会话 CTest 2/2 通过，[19 项 MQTT 场景](../../logs/check-mqtt-20261115-112854/summary.json)通过，含网页同源事件修改血量、100 次启停、身份错配、旧回调、失焦和自动重连。Broker 恢复后 4.118 秒完成五类重订阅。[压力回归日志](../../logs/t002-mqtt-100.log)记录一条 Broker 等待 PUBACK 超时；按[逐连接统计](../../logs/check-mqtt-20261115-112854/client-connection-counts.json)，红 3 下行和确认计数相差 5，蓝 103 全部相符。回归验证的是停止清理和后续新连接，不保证关连接时在途报文得到确认。 |
| L4 官方接口与实机 | 未验证。P-007 的真实接入身份、多终端授权和设备表现需现场核对。 |

- **复验与收尾**　窗口检查驱动修正了下拉选择定位及 Windows UI 自动化在控件刷新时的瞬时查询失败。最终通过记录见上表。另用 `-Cycles 1` [重跑原有全部 19 个场景](../../logs/check-mqtt-20261115-113124/summary.json)，[本次日志](../../logs/t002-mqtt-one.log)无 PUBACK 超时。结束时已退出本轮两个产品进程，端口 56020 已释放；开工前的 Debug 窗口仍在运行。
- **规划与版本**　更新本页及 06、07、08、09、11、12。Git 中将上轮遗留的接收依赖单列为 `570d04d`，本轮程序与检查入口提交为 [8e1f856](https://github.com/zwz-2021/RM27_Client/commit/8e1f856dade1ca98589caf75f073c6c0e64e9108)。已将本地主线快进并推送，随后用 `git ls-remote` 确认远端 `main` 的完整提交号一致。依仓库原有忽略规则，规划全文、测试日志和个人配置保存在本机。原有 `.gitignore`、`.vscode/settings.json` 工作区改动保留。
- **剩余与问题**　REQ-002 的其他席位、视频网卡参数以及 REQ-058 的完整席位和链路展示仍待开发。涉及 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)；P-002/003 仅沿用现有收包解释，P-009 沿用正文 QoS 上限。无新增协议疑问。下一项见本页顶部 T-052。

### 2026-11-15 步兵只读席位和零业务发布

- **范围与起点**　本轮是 REQ/T/AT-035、012 的步兵只读部分，以及 058 的本地席位展示，使用 002 的配置入口。依赖上轮五类接收、会话启停和恢复、可按 clientID 观察的 Broker。开工时 `main` 为 `f138724`，已有客户端、模拟器网页及脚本改动均保留。已读 11 月 14 日最终日志及[开工前已有的 11 月 15 日回归](../../logs/check-mqtt-20261115-085050/summary.json)。当时已验收包与恢复，源码仍缺少独立席位、主动拒绝和界面输入的检查。
- **依据**　步兵操作交给官方端、队内终端只读来自本队 11 月 7 日的分工。规则 §3.3.1（PDF 第 29 页）规定操作间接入范围。通信第 47–48 页规定 clientID 使用所连机器人 ID、消息名作 Topic 和五类下行的频率及最高 QoS 1，附录二第 80–81 页给出机器人 ID。制作规范 S46/S49 对应协议接入与实际接口测试，参赛手册未增加本地席位映射。`seat` 和 F6 均属于本地设置。P-002/P-003 已对照 09 指定的 RM26 客户端、模拟器及本项目现有映射，只在五类接收回归中使用。未改协议、模拟器消息或网页输入。
- **程序改动**　[示例配置](../../configs/infantry.example.json)选步兵席、红方 3 号；缺省席位的旧配置按原 ID 接收。窗口顶部分开显示本地席位与来源，连接卡显示配置的 clientID，实收静态身份单独显示。[会话的业务请求入口](../../libs/application/ClientSession.cpp)对步兵和未指定席位都返回拒绝。工作台“赛事操作”按钮和 F6 走同一入口，仅显示本地处理原因。收包诊断和操作提示分开，停止、启动、断线重试清理旧提示。非法席位在配置解析时拒绝。
- **复现与预期**　仓库根目录运行下列命令。第一条自建临时 Broker、运行正常模拟器和 Qt 检查并在结束时回收。后两条用于实际查看。工作台应显示“本地席位 · 步兵（只读）”和连接机器人 clientID 3。按 F6 或点击赛事操作会提示去官方操作端，收到新报文后血量仍会更新。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check-mqtt-receive.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\simulator\scripts\start.ps1 -CurrentRobotId 3
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 -ConfigFile configs/infantry.example.json
```

| 验证层级 | 本轮实测 |
| --- | --- |
| 构建及 L1 独立配置、状态和字节 | [Debug 构建](../../logs/t035-build.log)成功。[会话检查](../../logs/t035-session.log)覆盖缺省、显式未指定、步兵、非法值、席位独立于机器人 ID、不同连接状态下的重复拒绝及会话提示清理。[基础契约检查](../../logs/t035-basic.log)通过 CTest、五类独立字段/字节、Python/C++ 双向检查和 12 台静态身份负载。 |
| L2 模拟器 | 模拟器 10 项基础检查通过，覆盖五类发布、网页事件回执及红蓝数组映射。[基础检查日志](../../logs/t035-basic.log) |
| L2 逐连接抓包 | [Broker 收发记录](../../logs/check-mqtt-20261115-095034/console-broker-packets.json)区分测试订阅端、模拟器发布端、Qt 客户端。模拟器产生 614 条业务 PUBLISH。Qt 红 3 和蓝 103 分别回了 242 和 27 个 PUBACK，两端的业务 PUBLISH 都为 0。 |
| L3 自动 Qt/QML | [19 项场景全部通过，含 100 次启停](../../logs/check-mqtt-20261115-095034/summary.json)。同一红 3 步兵进程实际点击按钮、按住 W 并移动鼠标、转移焦点、在另一窗口松键。失焦时 HP321 更新为 323，断线后清空，恢复 4.037 秒订齐五类，经新身份显示 322。F6、停止时尝试及恢复期间均保持零业务 PUBLISH。[停启和恢复报文](../../logs/check-mqtt-20261115-095034/recovery-wire.json)。另验旧配置红 3 显示未指定、显式步兵蓝 103 和显式步兵配机器人 ID 1，席位未随机器人角色变化。 |
| L3 正常启动 | 通过 `run.ps1 -SkipBuild -ConfigFile` 启动单独的红 3 Qt 客户端，实际点击、在两个窗口间切换焦点、停止再启动并按 F6。确认客户端显示拒绝文字，Broker 重启后收到新 HP322。[正常入口汇总](../../logs/t035-normal-20261115-094700/summary.json)和[运行截图](../../logs/t035-normal-20261115-094700/08-f6-denied.png)。共捕获 3 次 CONNECT、15 条订阅及 15 条确认，544 个客户端 PUBACK，业务 PUBLISH 为 0。独立端口和测试窗口已释放。 |
| L3 错误配置 | 复核发现配置读取失败时，原组合根仍向展示层传入默认机器人 ID。已只在配置成功时设置身份，读取失败的来源卡显示“连接配置未加载”。[产品重新构建](../../logs/t035-product-build.log)后通过正常入口载入 `seat: 42`、机器人 103 的错误配置。窗口明确提示 seat 非法，无席位或 clientID，启动按钮禁用，按 F6 也无业务操作。隔离 Broker 收到 0 个 CONNECT，正常关窗返回 0。[错误配置实测](../../logs/t035-invalid-20261115-095139/summary.json) |
| L4 官方接口与实机 | 未验证。实际操作端授权、目标机显示与真实外设仍需现场条件。 |

- **修复后复验**　[最终 100 次启停](../../logs/check-mqtt-20261115-095359/summary.json)仍通过全部 19 项，恢复用时 4.123 秒，客户端业务 PUBLISH 为 0。[同一构建的正常窗口](../../logs/t035-valid-final-20261115-095358/summary.json)重连后收到 212 条下行并回了 212 个 PUBACK。连续快速关闭连接时，[Broker 日志](../../logs/t035-final.log)有一次等待下行 PUBACK 超时；[逐连接记录](../../logs/check-mqtt-20261115-095359/console-broker-packets.json)中红 3 的第 59 次连接收尾时有 3 条下行未观察到确认，后续连接仍继续收数。此检查的验收点是只读、清理和重订阅。
- **单次启停复验与收尾**　另用 `-Cycles 1` [重跑全部 19 项](../../logs/check-mqtt-20261115-095543/summary.json)，返回 0，日志没有再次出现 PUBACK 超时。检查结束时，本轮记录的 33 个测试端口均无监听，Qt 测试进程与本轮启动的产品窗口均已退出。已核对本轮新增的源码、协议文件差异、规划链接及 80 项需求的状态统计。
- **问题与剩余项**　涉及 [P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)；P-009 按正文 QoS 上限，P-002/P-003 沿用指定的既有接收解释，P-001 雷达未涉及。没有新增协议问题。REQ-012/035 的其他席位、完整发送调度和结果验收仍未完成。更新 06/07 下一小步、08 验收场景、09 问题边界、11 架构、12 启动指南及本页。规划与证据按仓库现有忽略规则保存在本机。下一项是本页顶部的个人只读配置保存与重开。

### 2026-11-14 五类 MQTT 接收断线后自动恢复

- **目标与依赖**　本轮完成 REQ/T/AT-013 的五类只读接收部分，连带复验 003、010、014、015、058、065 相关场景。使用工作树中已有的五类 codec、会话、展示模型、正常模拟器和 Broker。开始时 `main` 位于 `f138724`，原有客户端、模拟器网页、配置、构建和检查改动均保留。起点与 11 月 4 日的记录相符，接收器当时会在故障后退出，会话需要手动再启动。
- **原文与指定依据**　固定通信协议第 47–48 页规定机器人 clientID、五条消息名、服务器到终端方向及最高 QoS 1。比赛、单位、经济、静态、动态频率分别为 5/1/1/1/10 Hz。复核第 53–57、60–63 页，对照 schema 的五组 10/16/4/14/13 个字段，编号、名字、类型和限定符一致。身份查附录二第 80–81 页，QoS 示例差异查第 83–84 页。P-002、P-003 按 09 核对两季附录和指定源码，包括 RM26 的 `mqtt_publisher.py`、`state_manager.py`、`GameData.cpp`，以及当前模拟器和领域映射。比赛规则 §3.3.1、制作规范 S46/S49 与席位、接入测试相关，参赛手册没有另定重连间隔。本轮仅调整本地接收生命周期。
- **实现**　[MQTT 接收器](../../libs/transport/MqttDataSource.cpp)每次尝试使用独立回调上下文。失败后取消解析、清空邮箱、回收旧连接，由 Qt 单次定时器按 0.5、1、2、4 秒退避，连续失败保持 4 秒。五条订阅全部确认或手动重新启动时复位间隔。[会话](../../libs/application/ClientSession.cpp)在等待期间保留停止入口，清空五类数据、身份和旧诊断。已有 QML 绑定显示“等待重连”、原因和间隔。模拟器、网页和 schema 已能提供本轮所需消息。
- **启动与预期**　在仓库根目录运行下列命令。第一个命令会构建 Debug，在隔离端口停启 Broker 并回收测试服务。第二个命令供独立模拟器已运行时打开正常客户端。保持客户端开启，断线后应看到血量清空，重连后有匹配身份和新报文才恢复数值。若在等待时点停止，即使服务恢复也应保持已停止。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check-mqtt-receive.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 -Mode simulation
```

| 层次 | 本轮实际运行与证据 |
| --- | --- |
| 构建与 L1 | [最终 Debug 构建](../../logs/t013-final-build.log)成功。[固定 PDF 对照](../../logs/t013-contract-final.log) 57/57 个字段吻合。`check-basic-data.ps1 -SkipBuild` 通过 CTest、五类独立字节及 Python/C++ 双向检查、12 台模拟器负载。[协议与基础检查](../../logs/t013-basic.log)。[basic_session](../../logs/t013-final-session.log) 通过，覆盖五值清空、未订齐拒收、旧身份不能放行、停止后拒收迟到数据、状态通知中立即启停以及原有 100 次停止检查。 |
| L2 | 模拟器 10 项基础发布和网页事件检查全部通过。独立 AMQTT 记录客户端 CONNECT、逐条 SUBSCRIBE 与对应 SUBACK，并按收发方向统计业务 PUBLISH。[基础检查日志](../../logs/t013-basic.log) |
| L3 真实 Qt/QML | [最终 17 项场景全部通过，含 100 次启停](../../logs/check-mqtt-20261114-195142/summary.json)。网页同用事件→正常模拟器→Broker→实际 QML 的红 3、蓝 103 检查通过。红 3 的独立停启场景中，HP 从 321 清为空，再等新身份和新值显示 322。五次实际等待分别为 499、1000、2000、4001、4001 毫秒。Broker 恢复后 4.040 秒订齐五类，符合本地建议的 10 秒目标。[恢复报文](../../logs/check-mqtt-20261114-195142/recovery-wire.json)显示中断前后各 1 次 CONNECT、5 个 QoS 1 订阅、5 个成功 SUBACK，客户端业务 PUBLISH 为 0。等待中点停止后重开 Broker，未观察到连接。 |
| L3 旧报文与异常 | 独立故障服务先送匹配身份及血量 444，收到两条 PUBACK 后，在末条 SUBACK 发出前关掉旧连接。新连接订齐五条且先收到比赛消息时，身份、HP 仍空，收到新的身份和 322 后才显示 322。[两次连接的原始报文记录](../../logs/check-mqtt-20261114-195142/fault-abandoned-wire.json)。另验连接/订阅拒绝、超时、末条 SUBACK 延迟、仅一类数据过期、静态身份积压和等待中退出。[Qt 恢复状态](../../logs/check-mqtt-20261114-195142/qt-recovery.jsonl) |
| L3 正常启动 | 通过 `run.ps1 -SkipBuild -ConfigFile` 启动产品 exe，红 3 在同一端口两次连接，各订阅五条 QoS 1。[最终正常入口复验](../../logs/t013-normal-final-20261114-195159/summary.json)测得 Broker 恢复到客户端报告就绪为 1.151 秒。第二次中断期间关窗，222 毫秒内正常退出，启动器返回 0，记录了 `client.stop`。此前一次启动碰到链接器正在写 exe，[首次记录](../../logs/t013-normal-20261114-194210/summary.json)保留，构建结束后[首次成功](../../logs/t013-normal-20261114-194358/summary.json)，最终构建再次通过。 |
| L4 | 官方裁判设备、授权、目标机和机器人均未验证。恢复时长为本机隔离 Broker 实测。 |

- **复核与修复**　订阅被拒时，固定 Paho 把 SUBACK 0x80 送至失败回调。修复后保留该次连接的首个失败原因，[界面诊断](../../logs/check-mqtt-20261114-195142/qt-reject.jsonl)可见被拒 Topic 和返回码。会话先完成状态更新再发出清理通知，启动调用返回前校验代次，防止同步停止/再启动被外层调用覆盖。首次 PDF 文本抽取未处理数字内的排版空格，复核原页并统一去除版面空白后重新比较通过。最终构建、L1、真实 Qt/QML 完整检查和正常入口均已复验。
- **规划维护**　更新 06、07 的下一项，08 的 T-013 恢复场景，09 的已有问题复验边界，11 的连接生命周期，12 的启动排查及本页。02、07、08 原有日期的审计表保留。规划和日志在本机工作区，既有 Git 忽略规则包含这些文件，本轮未提交。
- **问题与后续**　P-002/P-003 沿用用户指定范围，P-004 保留时间原值，P-007 官方授权待验，P-009 继续按正文上限。P-001 雷达未涉及，无新增协议问题。[问题记录](09_Open_Questions.md)。REQ-013 余下的其他消息和实际业务请求不重放按相应任务复验，运行中更换机器人配置仍需重启。下一步见本页顶部。

### 2026-11-08：完成自定义终端客户端赛季规划 Markdown 版

- 中文 PlantUML 架构图按“外部设备与服务”统一了分层底色、模块填充、实线边框、文字和连线。规划状态用名称后缀表示。已重新渲染[中文预览](../figures/client-layered-architecture-zh.png)，核对四个区域及十九个模块共用样式；配色仍可在[源码](../figures/client-layered-architecture.puml)开头修改。
- 按用户要求将[PlantUML 源码](../figures/client-layered-architecture.puml)中的图层、模块、图例与箭头标签改为中文，保留实际类名及协议名。配色集中于文件开头。已用 PlantUML 1.2025.4 渲染[中文预览](../figures/client-layered-architecture-zh.png)，并用临时配色确认现有模块和图例同步变色。
- 初版三层架构图曾使用英文标签，保留当时的[英文预览](../figures/client-layered-architecture-en.png)。已核对三层排列、六个现有模块、十个规划模块及视频帧直达显示层的路径。
- 按用户提供的分层示例更新专项 §5.2，正文内嵌[三层架构图](../figures/client-layered-architecture.png)，并提供[矢量原图](../figures/client-layered-architecture.svg)。核对现有模块和规划席位与源码及架构文档的对应关系，渲染检查中文标签、边框和视频帧路径。直接打开文档即可查看，本轮为图文修改，现场身份与图源继续见[问题记录 P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)。
- 专项 §5.2 已换为当前接收架构的类图，并提供[PNG 图](../figures/client-core-classes.png)。核对数据源继承、会话引用、状态组合和 QML 属性绑定，实际渲染检查了七个节点和八条关系。阅读图无需启动程序。
- 专项第 5 节更新为“技术选型”和“客户端架构”。对照 CMake 配置、`ClientApplication`、MQTT 接收器、会话及展示模型核对了五类消息的实际流向，视频及上行按规划中的模块说明。直接阅读[专项规划](../RMUC2027自定义终端客户端赛季规划.md)可见选型表和架构图，本轮检查覆盖文档结构和源码对应关系。
- 第 4 节按普通 Windows 笔记本重写了选机建议和四席接线安排。直接打开[专项规划](../RMUC2027自定义终端客户端赛季规划.md)可查看配置表；已核对其帧率和本地处理耗时目标与第 7 节一致。候选机器的解码、外屏和供电表现留待实测。
- 依照复旦开源报告的功能清单结构，将专项第 3 节展开为“核心模块清单”和“UI 界面需求清单”。前表给出各模块的职责、功能与实施优先级，后表列出各席位的画面、操作条件、反馈和快捷键安排。直接打开专项第 3 节即可阅读。已检查两表的列数与席位边界，项目问题仍见[09 问题记录](09_Open_Questions.md)。
- 后续按用户要求重写“核心研发功能点”，以五段正文说明重装操纵与装配、步兵只读图传、指挥地图及哨兵和飞镖操作。直接阅读专项第 2 节即可；本轮仅校核文案和席位边界，P-005、P-007 的现场验证状态见[问题记录](09_Open_Questions.md)。
- 交付独立的[赛季规划正文](../RMUC2027自定义终端客户端赛季规划.md)。打开文件即可阅读八个专项章节和进度、预算两张附表。章节对应复旦大学星云 EGA 开源规划的自定义客户端节点，现状和验收目标取自本队已确定的三席方案及项目记录。
- 本轮核对原 Wiki 八个子章的顺序、11 月 4 日五类实收基线、席位分工、内部工时及预算测算。Markdown 的本地链接、标题层级、表格及人天/金额合计均作静态检查。阅读无需启动程序。本次为文稿交付，工程指标留待实施，控制器载荷、P-005 限制行为和 P-007 正式席位权限仍需联调。

### 2026-11-08：编写论坛报告的自定义终端专项

> 2026-11-21 复核：下列三个导出文件当前均不在本机工作区，原“可直接打开”仅保留为当时的交付记录，当前链接不可用。本轮不重新制作这组历史成果；本轮代码、手测和检查证据使用上方 2026-11-21 条目的有效链接。

- 按用户指定的复旦大学星云 EGA 战队 RMUC 2026 自定义客户端开源示例，对照 RMUC 2027 官方模板 **3.2.7 自定义终端**，编写了可合并到全队论坛报告的三席专项。[正文](../../outputs/20261108-client-plan/RMUC2027自定义终端客户端专项规划.docx)、[进度与实施表](../../outputs/20261108-client-plan/RMUC2027自定义终端客户端专项进度与实施表.xlsx)、[预算表](../../outputs/20261108-client-plan/RMUC2027自定义终端客户端专项预算表.xlsx)可直接打开，无需启动客户端。
- 正文按战术定位、需求清单、技术方案、可行性与风险、人力安排五部分组织。工作包净投入40人天，四席全部新配的预算情景为13,430元；两者均为专项拟定值，队内需核实名单、实际可用时间、库存和报价后再合并到全队材料。
- 核对了六页正文的渲染、各章与三席需求、Excel排期和预算公式。文档内已有五类消息的本地证据与拟验收的图传/控制指标分别表述。P-005限制来源和P-007身份/图源仍按[问题记录](09_Open_Questions.md)等待现场核对。本轮为材料编制，未进行新的功能或设备测试。

### 2026-11-07：按三席实际用途调整开发流程

- 用户已确定重装使用自研主客户端读取队伍控制器，以 `CustomControl` 经图传将操纵数据送达机器人侧 `0x0311`，用HDMI在官方屏上显示。步兵使用官方端操控，自定义端全程只读，在飞镖命中期间继续显示实际接收到的合法新帧。指挥手保留既定的地图、哨兵干预与飞镖交互目标。
- 更新了入口、需求、协议使用范围、开发路线、任务、验收、架构、问题记录中的项目范围及[14 席位研究](14_Season_Client_Study.md)。打开[06 开发路线](06_Development_Roadmap.md)可看到三席交付和依赖顺序，打开[08 验收](08_Test_and_Acceptance.md)可看到只读抓包、控制器样本到机器人响应、HDMI显示及指挥席权限的验收方法。文档直接阅读，无需启动程序。
- 实际检查：核对现有接收器及模拟器的控制消息入口，逐项比对80组REQ/T/AT编号、任务和需求前置关系，检查依赖无环、规划链接和表格。本次没有构建、运行客户端或进行官方设备测试；三席功能仍按后续任务实施。
- 队内控制器接入、载荷含义与停控行为以设备样本和机载端约定为依据；它属于工程对接，不新增官方协议问题。涉及P-005飞镖图传与其他限制、P-007指挥席身份/图源，均保留实际验证边界，详见[09 问题记录](09_Open_Questions.md)。下一项为T-013，随后S3重装输入与S4步兵图传可并行。

### 2026-11-06：汇总当前规划中的终端定位

- 对照需求、任务、路线及[赛季研究](14_Season_Client_Study.md)，区分统一客户端的开发目标、先辅助使用的部署建议，以及各席位成为主操作端前的官方与实机验收条件。当前五类接收范围与实现相符。
- 查看赛季研究中的“三种工作台”和“赛季交付顺序”即可，无需启动程序。本轮为规划摘要，现场身份与权限仍见[问题记录 P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)。下一项程序任务仍为 T-013 五类接收自动恢复。

### 2026-11-06：复核重装和指挥席是否必须配自定义终端

- 在[赛季研究](14_Season_Client_Study.md)补充了配备上限、官方端执行装配和指挥操作的依据，以及两季自制控制器与机器人之间的通信路径。本轮属于赛季规划答疑。
- 核对结果：2026主操作间列有RS232，`0x0302` 与 `0x0311` 当季已并存。2027操作间设备表未列RS232，协议未列旧 `0x0302`，终端发送 `CustomControl` 对应机器人侧 `0x0311`。设备上限和额外HDMI屏支持两个席位选配终端，队伍选择的自定义输入方式可以使终端成为该方案的必要部件。
- 直接打开研究文档相应小节即可对照页码和两条路径，无需启动程序。现场控制器、官方接口和指挥席权限未验证，后者沿用[问题记录P-007](09_Open_Questions.md#p-0072027操作端身份与通信旧称映射)。本轮不涉及新协议缺口。

### 2026-11-05：赛季客户端定位与两季规则及开源研究

- 本轮范围：用户请求的规则深度解读、公开客户端用途与实战证据对比、2026至2027变化、可行产品目标，属于规划研究；没有推进S2后续开发。
- 交付：[14赛季研究](14_Season_Client_Study.md)，并在开发入口增加链接。使用固定四份2027 PDF及用户指定目录中的2026比赛规则V2.2.0、制作规范V2.0.0、通信V2.0.0；没有网上替换原文。检索并核对复旦、ACE、Shark、PFA、东南大学、rmuc和北航2027接口等公开样本，区分源码功能、作者比赛使用自述和未验收状态。
- 主要结论：自定义终端可承担完整操作界面，也可与官方端分工；同一时刻键鼠控制源仅一个。2027允许操作间终端有线互联；指挥手以地图为主是合理设计，但不能断言没有任何图源或凭UI切换获得权限。核对了指挥侧终端数量合并单元格、额外HDMI屏、自备供电和图传模块配置。26到27终端消息36变32，上行30字节变60字节；地图上下行拆分在指定26版本已存在。
- 规划纠正：固定规则PDF112明确自定义终端仍正常接收图传等数据，原R-26不能作为飞镖命中后本端必须自行黑屏的依据；更新01、02、07、08、09中的适用范围，10保留历史结论并加后续复核入口。黄牌/过热/后勤责任、全部自制界面元素的适用范围及现场实际行为继续见P-005；指挥身份、合法图源和多终端部署继续见P-007。没有新增P编号，也没有把P-005/P-007或任何功能改成已验收。
- 实际检查：全篇提取/检索四份2027 PDF和三份2026对照PDF，细读客户端相关完整页；目视核对终端数量、飞镖、后勤、黄牌、机库与图传配置等关键页。读取当前接收器、会话和最小页面核对当前实现范围；公开源码和两季规则各作独立复核。9份涉及文档的185个本地链接及锚点检查通过，研究报告表格列数/代码围栏/编码检查通过，四份固定2027 PDF的SHA-256与研究前及01既有指纹一致；这些不是客户端功能测试。
- 查看方式与预期：直接打开[14赛季研究](14_Season_Client_Study.md)，应看到规则结论、页码、官方设备关系、两季对照、开源证据、五种产品类型、三种工作台和分层验收。阅读不需要启动程序，原启动方式保持[12启动指南](12_Build_and_Run.md)。
- 尚未完成/未验证：没有运行Qt、模拟器、构建或功能测试，没有官方/实机联调；图传持续显示、具体权限、控制源切换、目标机性能、混合使用和回到官方端仍未验证。产品建议尚未替队伍选定最终承诺范围，不删减现有需求，不新增私有业务，不修改源码、原PDF或旧项目。当前程序状态和下一小步保持上文记录。

### 2026-11-04：S2 五类 MQTT 接收与真实 Qt 最小闭环

- **范围与依赖：** 主范围为 REQ/T/AT-002、003、009、010、011、015，完成同一闭环必要的 014、016～020、058、063～065 切片，复验 005～008；界面只提供基础接收观察。先读 AGENTS、README、06、13、09、07，并核对实际代码和本地通信 PDF47～51、53～57、60～63、80～81、83～84页。P-002/P-003 另读旧客户端与实际模拟器，并对照两赛季附录；具体来源见09。本轮只需现成五类契约，无需等32条消息全部迁移。原始PDF、schema与旧项目均未修改。
- **开始时的工作树：** `main` 本地 HEAD 为 `f138724`，比本地 `origin/main` 多2个提交，工作树干净；没有 fetch/pull。下条同日 Git 核对记录描述的是更早的 `7a20894` 状态，保留其历史结论。本次开发不覆盖已有用户修改。`/docs/` 仍按既有规则被忽略，规划已写入本地，但普通 `git status` 不列这些文档；未调整忽略规则或提交。
- **实际实现：** 固定 Paho C 1.3.15 源归档和 SHA256，用现有 Qt MinGW 构建异步 TCP MQTT 接收器；配置 host/port/robotId/超时，十进制 clientID，clean session，逐条订阅五类精确 Topic、QoS1，全部 SUBACK 成功才显示订阅就绪。Qt 主线程解析并维护逐消息状态；回调队列有界，静态身份按到达顺序保留，避免跨身份数据混入；缓冲期间的时间计入数据年龄。连接/订阅失败、超时、队列溢出均清空并提示，停止隔离旧会话回调和回收连接。无自动重连、业务发布或系统网卡修改。
- **可见结果：** 最小页显示来源、身份、血量、浮点热量、比赛原始时间/比分、经济、八项血量与 P-002 六槽弹量、逐 Topic 状态及错误。uint64 经字符串到 QML，缺失显示 `—`、显式零显示0；身份错配清空归属相关值。Game/Dynamic 1秒、其余3秒无更新判过期并隐藏旧值（250ms检查，本地诊断参数，不是官方规则）。无ID的单位/经济/动态消息需本会话匹配且未过期的静态身份。`simulation` 改为外部接收，旧心跳另置 `preview`；网页更新说明，不改变现有发送含义。

启动与预期（仓库根目录，开发环境已配置）：

```powershell
# 独立模拟器启动脚本需要可用 Broker；默认管理方式需要 Docker，详见12。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\simulator\scripts\start.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 -Mode simulation
# 本轮自动复现自带临时 AMQTT 和端口，不要求 Docker，也不会停止用户服务。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check-mqtt-receive.ps1 -SkipBuild
```

打开 `http://127.0.0.1:8000`，保持当前机器人和客户端配置相同（默认红1），在动态输入将自身血量设为321并发送，应在 Qt 看到321及对应身份、外部模拟器来源。停止后全部数据清空，恢复 Broker 后本轮需手动启动。改配置须重启客户端。完整依赖/个人配置/端口和启动方式见 [12](12_Build_and_Run.md)。

| 验证层级 | 本轮实际检查、结果与证据 |
| --- | --- |
| 构建与L1独立契约/状态 | `scripts/build.ps1 -Configuration Debug` 最终返回0，日志 `logs/s2-build-debug-recheck.log`。`scripts/check-basic-data.ps1 -SkipBuild` 返回0：CTest protocol_basic、五类PDF独立字段/字节、Python↔C++全字段及12台P-003负载通过，见 `logs/s2-basic-check.log`。CTest basic_session 通过跨Topic不互相擦除、零/缺失、权威时间修正、身份、过期/恢复、缓冲老化、100次停止回调及配置边界，见 `logs/s2-mqtt-check-final.log`。`python -m simulator.tools.release.generate_base_protobuf --check` 通过，见 `logs/s2-generation-check.log`。 |
| L2模拟器/服务单侧 | 现有10项基础发布/网页事件检查通过（同 basic 日志）；本轮脚本实际启动正常 create_app/Socket.IO/发布线程与临时 AMQTT，保留实际 MQTT payload 及独立故障服务的 CONNECT/SUBSCRIBE 记录。五条订阅及十进制身份、QoS1经独立线格式核对。 |
| L3真实Qt/QML自动闭环 | `scripts/check-mqtt-receive.ps1 -SkipBuild` 返回0，**13场景、100轮真实启停全部通过**，汇总 [summary.json](../../logs/check-mqtt-20261104-215037/summary.json)。红3/蓝103网页事件→Broker→产品接收器/会话/VM/实际QML显示321，包含322更新、12.5热量、uint64最大值、红蓝映射及停止清空；独立字节覆盖retain拒绝、坏包、零/缺失、错身份、Dynamic单独过期/恢复；10组跨身份突发从未赋入/显示其他机器人HP444。独立故障服务覆盖订阅就绪无数据、拒绝、连接超时、末条SUBACK延迟时不把旧包刷新、断线清空后手动重启、静态身份队列超限，以及TCP拒绝。截图 [红方](../../logs/check-mqtt-20261104-215037/qt-red.png)、[蓝方](../../logs/check-mqtt-20261104-215037/qt-blue.png)，逐状态JSONL、报文和服务日志同目录。 |
| L3正常启动入口/实际浏览器 | 使用 `scripts/run.ps1 -SkipBuild -ConfigFile logs/s2-manual-ui/config.json` 连接本轮临时端口53023/53024，实际浏览器红3输入322再321，客户端跟随并显示321；点停止清空。再以 `official-local.json` 用official模式显式连接本地测试Broker，640×480布局可滚动；停止后 Ctrl+Shift+T/D 不注入数据，再启动恢复321。覆盖COV-01在当前基础页的部分场景，不代表未实现的飞镖/输入上行已验收。配置和正常启动JSONL在 `logs/s2-manual-ui/`；两个客户端均正常关闭、脚本返回0，临时网页/Broker正常退出，53023/53024无监听。 |
| L4官方设备/实车 | **未验证**：本轮无官方接收端、终端身份权限、真实机器人或目标Windows设备；official模式指向本地Broker的检查不算官方验证。Docker/Mosquitto部署、Release/发行包、125%/150%DPI、长时性能未在本轮验证。 |

- **失败与修复：** 开发过程中信号签名变动后曾出现旧MOC链接失败，重新完整构建解决；首次100轮检查在约第61轮遇到 Windows 控制文件共享竞争，`logs/check-mqtt-20261104-214415/summary.json` 保留失败。测试程序现读完即关文件、写端对短暂占用有界重试，完整100轮重跑通过。复核另修复静态身份合并可能掩盖中间切换、缓冲报文出队时年龄被刷新两处风险，并分别以突发身份、延迟SUBACK/过期回归通过。最后将未知阶段时的“尚未结算”改为中性说明，增量构建通过（`logs/s2-build-final-review.log`）；以 `-Cycles 1` 复验全部13场景通过（`logs/s2-mqtt-review-check.log`、[复验汇总](../../logs/check-mqtt-20261104-215945/summary.json)），其中48条缺失阶段实际网络观察均不再断言尚未结算（`logs/s2-ui-wording-check.log`）。仅展示文案变更后未重复100轮；前述100轮证据保留。未隐藏失败记录。
- **最终复核：** 正常 `scripts/run.ps1 -SkipBuild -Mode preview` 仍可观察演示心跳，停止清空且关闭返回0，日志 `logs/s2-preview-console.log`；没有五类比赛数据注入。`git diff --check` 通过，本轮七份规划文件本地链接无缺失；80项状态复算为4/24/52，见 `logs/s2-planning-check.log`。原始PDF和基础schema无差异。
- **范围边界与剩余项：** 本轮五类局部验收通过，不把 REQ-009/010/011/014/015 或完整S2写成已完成；23类全部下行、自动重连、配置编辑保存/运行中身份切换、全局控制状态与护盾完整显示、时间插值与完整跨局清理、命令/UDP/角色业务仍未完成。无ID消息的归属只适用于单一机器人发布源，不能混接多个机器人的同名Topic。接收层自有缓冲有界，不声称Paho所有内部内存或整机负载已验收。模拟器保留的旧业务没有随本轮接收变成RM27合规实现。
- **问题与规划：** 涉及 P-002/P-003 的指定约定、P-004 倒计时单位仍只显示原值、P-007身份权限未验证、P-009采用正文最高QoS1；P-001未涉及，没有新增P编号，见 [09](09_Open_Questions.md)。更新03实现补记、07切片依赖、08验收场景、09验证边界、11架构、12启动和本文件；02/07/08原日期的审计表保留。下一小步为本页顶部 **T-013 五类接收自动恢复**，本轮到此结束。

### 2026-11-04：核对当前工作树与本地 Git 提交差异

- 范围为 REQ-074 / T-074 / AT-074 的版本状态核对，只查看本地历史、工作树和实际代码；除本条进度补记外没有修改程序、配置、原始 PDF 或问题状态，没有推进后续功能。
- 复现入口：在仓库根目录执行 `git status --short --branch`、`git branch -vv`、`git log --all --date=iso-strict --oneline`、`git diff HEAD --stat`、`git diff --cached --stat` 和 `git ls-files --others --ignored --exclude-standard docs`。预期区分当前目录、本地已提交版本和本地保存的远端引用，不把未提交成果算作提交记录。
- 实际本地最新提交为 `7a20894`（2026-10-30，更新规则和协议文档以及开发流程）；`main` 比本地 `origin/main` 的 `5d975c2` 多 1 个提交。没有执行 fetch/pull，不能据此判断 GitHub 当前最新状态。
- 查看时已有 20 个已跟踪文件修改、4 个已跟踪文件删除、14 个未跟踪新文件，暂存区为空；已跟踪差异为新增 635 行、删除 1626 行，不包括新文件和被忽略文件。工作区 `.gitignore` 新增 `/docs/`，导致 48 个未跟踪文档及辅助文件被忽略，其中包括现用 planning 文档、历史归档和 2026 对照协议；四份已跟踪的固定 2027 PDF 没有变化。四份旧文档删除与新规划文件被忽略须分别看待，普通暂存不会自动加入后者。本次没有调整忽略规则或暂存内容。
- 功能差异：新增五类基础消息 schema、领域对象、C++ 编解码、固定 Protobuf/Abseil 构建依赖及离线检查；模拟器迁移这五类消息、机器人状态及网页基础输入；规划改为 planning 入口。Qt 网络收包和正式数据显示链路仍未接入，独立模拟器部署在旧提交中已存在，不能当成本次新增能力。
- 本次没有构建、运行功能检查、启动客户端/模拟器或验证官方设备；历史检查保留原日期与边界。涉及 P-002/P-003 的已有基础实现，未新增规则或协议问题，原有待确认/未验证状态继续以 [09 问题记录](09_Open_Questions.md) 为准。REQ 状态不变，下一开发小步仍为既定 S2 首个接收切片，本次未实施。

### 2026-11-03：统一规划和开发记录入口

- 整理范围为开发文档。[06 路线](06_Development_Roadmap.md)、[07 任务](07_Task_Backlog.md)、[08 验收](08_Test_and_Acceptance.md)成为开发入口，[09 问题记录](09_Open_Questions.md)收录原问题及用户处理说明。架构和运行说明见[11 架构](11_Architecture.md)、[12 构建与运行](12_Build_and_Run.md)。
- [10 独立审查](10_Coverage_Review.md)保留原审查时点的证据和统计。后续修订与验收的对应关系见[07 任务](07_Task_Backlog.md)及[08 验收](08_Test_and_Acceptance.md)。旧路线、问题原文和备查来源保存在[历史归档](history/README.md)。
- 打开 [规划入口](README.md)，可以依次查到当前任务、验收、问题与进度。移除六份旧入口后检查了活动文档的本地链接和标题锚点，全部通过。23 份原文快照与归档前的指纹一致，80 组需求、任务和验收编号可对应，9 项审查发现已关联到任务。对照归并前的 111 个非文档文件指纹，源码、脚本、配置、PDF 等内容一致。
- 本轮没有运行客户端、模拟器或比赛设备。程序进度仍以 S1 基础准备的限定成果为准，下一项为 S2 首个 MQTT 接收切片。协议处理范围仍见 09。

## 旧路线中的原有进度

以下按原路线的时间顺序保存实际改动和检查记录。文中的“本文件”“本步”指当时的六步路线。引用已迁到现用入口或归档，原文见[旧路线快照](history/originals-2026-11-02/docs-root/development-roadmap.md.txt)。

### 2026-10-31：第 1 步基础数据准备与检查

实际改动在 `libs/domain/BasicData.h`、`libs/protocol/`、模拟器状态/发布器和网页中，不是只修改进度文字。只推进了本步，未开始第 2 步客户端 MQTT 接入。

本节保留当次实施及检查历史；其中 P-003 的“省略发送、待确认”已由后续 2026-11-01 用户说明和下节修复取代，不能再作为当前隔离依据。

| 项目 | 本次已更新 | 本次未更新 / 未验证 |
| --- | --- | --- |
| 比赛阶段 | `GameStatus` 阶段 0–5，网页显示协议原名；非结算结果/原因发送 255，手工结算未给结果时保留 optional 未提供 | 完整比赛判胜和跨局流程不在本步验证范围 |
| 比赛时间 | 剩余/已过均保留 int32 秒；可手工设置并暂停固定测试值 | 客户端网络倒计时、断流/过期处理留第 2 步 |
| 机器人编号 | 按附录二识别角色；网页支持红/蓝 1、3、4、5、6、7，1 为重装，2/102 保留且不供当前机器人选择 | `robot_type` 数字编码缺失，按 P-003 省略发送；飞镖/雷达业务未迁移 |
| 血量 | 全局按己 1/3/4/7、敌 1/3/4/7 八项；当前机器人血量与网页共用状态；基地和固定 R/B 前哨血量发送正确字段 | 基地/前哨控制状态、伤害、累计控制度业务未迁移，对应 optional 不发送 |
| 热量 | 自身当前热量保留 float、小数；最大热量和每秒冷却速率进入静态消息；动态第 4 字段改为保留位 | 自动热量规则与处罚未按 RM27 验证；基础手工值保持不被旧自动冷却覆盖 |
| 允许发弹量 | 自身剩余允许量保留 uint32；P-002 全队剩余累计量保留 int32，按已读取的六项基准映射，网页分别设置 | 不代表实弹库存；兑换/消费指令闭环留后续任务，官方数组对应未验证 |
| 经济 | 己方当前经济 uint32、累计经济 uint64；红蓝分别保存并按当前视角发送，网页累计值使用十进制字符串防精度丢失 | 自动收益/消费规则和指令扣费未迁移 |
| 依赖与启动 | 固定 Protobuf v29.3、Abseil 20240722.0、源归档 SHA256，同一 Qt MinGW 编译；保留客户端及模拟器原启动入口 | 首次依赖构建需下载且较慢；独立发行包、目标机和官方设备留后续步骤 |

Codex 实际运行的检查：

- 原 `scripts/build.ps1 -Configuration Debug` 构建成功，生成客户端与离线检查器；`scripts/check-basic-data.ps1 -SkipBuild` 通过 CTest 及 Python/C++ 双向检查。使用独立 PDF 字段表和人工核对字节样本，覆盖五类全部字段、未提供与显式零/false、uint64 最大值、负秒数/弹量、浮点热量、未知值/附加字段、截断包和错误数组长度。
- `python -m simulator.tools.check_base_data` 的 9 项检查通过：实际发布 payload、红蓝八项血量与 P-002 六项、固定 R/B 前哨、机器人切换、5/10/1 Hz 周期、整数/float32 边界及输入失败回执；新旧生成代码检查和原 11 项生成器测试均通过。无效输入在写状态前拒绝，不留下部分修改。
- 独立模拟器 smoke 使用临时测试 Broker，实际捕获五类基础消息并检查 HTTP/Socket.IO 操作；这是模拟器报文验证，不是 Qt 客户端真实收发验证。
- 真实浏览器操作：红 3 号血量 322、热量 12.5、全局累计弹量 -17 保存后经刷新保持；自身剩余允许量另设 99；切到蓝 3 再切回，仍保留红 3 的数据。阶段设 4、剩余 -1 秒、已过 123 秒并暂停成功；累计经济 `18446744073709551615` 跨刷新保持完整数字。检查中发现并修复编辑被刷新覆盖、表单旧值未同步的问题。
- 原 `scripts/run.ps1 -SkipBuild -Mode simulation` 实际打开客户端，演示心跳正常，关闭后脚本返回 0，日志包含启动/停止/退出；本步未把它改成网络比赛数据显示。
- 原模拟器 `start.ps1`、`check.ps1 -Runtime`、`stop.ps1` 使用临时本地 Broker 和独立测试端口实际通过：成功后台启动，HTTP/MQTT 健康检查通过，停止只回收自己的服务，复用 Broker 保持可用；最后回收临时 Broker，原 8001 网页测试服务未受影响。本机 Docker daemon 未运行，因此 Docker 容器部署未验证。

用户可操作的最短步骤（从仓库根目录执行）：

```powershell
# 本步只观察网页，不要求 Broker 或 Docker；关闭此终端中的服务用 Ctrl+C。
.\simulator\.venv\Scripts\python.exe -m simulator.server.main
# 离线重复检查客户端/模拟器共用数据：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check-basic-data.ps1 -SkipBuild
```

浏览器打开 [模拟器网页](http://127.0.0.1:8000)，应看到顶部“第 1 步：2027 基础数据准备”、当前机器人静态/动态输入和经济输入。改基础表数据后离开输入框应用；自身弹量等表单点击对应发送按钮保存。无 Broker 时程序会打印 MQTT 不可用，网页仍可编辑；“链路在线”表示网页连接本机服务。原 `simulator/scripts/start.ps1` 的 Broker 管理方式保持，日常完整启动仍见 [脚本说明](12_Build_and_Run.md#6-模拟器-windows-启动方式与全部参数)。

尚未完成/未验证：Qt 客户端真实 MQTT 收发、操作指令、断流恢复、UDP 图传、完整比赛流程、发行包与实车/官方接口。Release 本轮未重新构建。P-001 本步未涉及，P-002 已按指定依据完成基础准备与离线验证，P-003 仍待明确编码，详见 [问题记录](09_Open_Questions.md)。下一项是在后续任务中执行第 2 步，本次没有提前开始。

### 2026-11-01：修复第 1 步遗留的 P-003

按用户要求，先在 [P-003 处理说明](09_Open_Questions.md#p-003机器人类型数字编码) 记录原话、适用范围和待实施状态，再核对本地两版 PDF 与同级 `RM26_Client` 的实际发送/接收，记录具体约定后修改程序。证据和两赛季对照见 [P-003 对照报告](history/p003-reference.md)。没有修改 PDF 或旧项目，没有推进第 2 步。

实际更新：

- **客户端基础数据：** `RobotStaticData::role()` 采用有效 ID 优先、类型后备的解释；1 为重装，2 为保留，3/4/5 步兵，6 空中，7 哨兵，8 飞镖，9 雷达。缺失、零、未知数字继续保留；类型后备不补造机器人 ID 或阵营。原始类型 10/11 未获得定义；基地/前哨的 ID 仍按附录识别。
- **模拟器实际消息：** 默认和红蓝切换时同步类型，`RobotStaticStatus` 第 5 字段从原来省略改为实际发送；仍为 uint32 optional、1 Hz、最高 QoS 1，其他 13 字段和其余基础消息定义未改变。本步保持原 12 台机器人，不增加保留编号或角色业务。
- **网页：** 当前静态状态显示“类型编号 / 名称”，随顶部机器人选择更新；发送静态表单时携带匹配的类型。非法或错配输入会返回明确错误，并保持原状态，避免把重装写成哨兵或旧工程。
- **检查入口：** 保留原构建/运行脚本和 `scripts/check-basic-data.ps1`。离线检查器新增 `--decode-role RobotStaticStatus FILE`，只在诊断 JSON 显示解释结果，不增加通信字段。Python/C++ 检查增加全部 12 台模拟器实际负载的类型和角色对照。

Codex 实际检查结果：

- 原 `scripts/build.ps1 -Configuration Debug` 构建通过，生成客户端与新的离线检查器；`scripts/check-basic-data.ps1 -SkipBuild` 返回 0。CTest 1/1、五类消息双向样本、P-003 类型解释、有效红蓝 ID 优先、缺失/零/未知原值保留均通过；模拟器实际编码的全部 12 台机器人静态消息交给 C++ 后，类型和角色对应正确。日志在 `build/p003-client-build.log`、`build/p003-basic-check.log`。
- 模拟器基础检查 10 项通过，新增 12 台默认值、切换、实际第 5 字段存在性及非法/错配类型原子拒绝；原比赛阶段、时间、血量、热量、发弹量、经济及周期检查仍通过。共享 Python 生成漂移检查和网页 JavaScript 语法检查通过。
- 独立模拟器临时 Broker 冒烟通过，实际收到静态第 5 字段，初始重装类型为 1；这项检查没有接入 Qt MQTT。
- 真实浏览器依次选择红 1、蓝 1、蓝 4、蓝 5、红 6、蓝 7、蓝 6，分别看到正确的类型编号/名称，静态表单提交成功且无网页错误。已有 8000 服务保持运行，检查使用临时 8002 服务与独立 MQTT 端口，检查结束正常关闭临时服务。截图在 `build/p003-web-type.png`。

启动和观察方法保持原样：重启已运行的模拟器，再打开 [模拟器网页](http://127.0.0.1:8000)。顶部选红 1 或蓝 1，应显示 `1 / 重装`；选红/蓝 4、5，应显示 `4 / 步兵`、`5 / 步兵`；选红/蓝 6 为 `6 / 空中`，红/蓝 7 为 `7 / 哨兵`。2/102 仍不在当前机器人选项中。仅观察网页也可从根目录运行 `.\simulator\.venv\Scripts\python.exe -m simulator.server.main`；完整启动仍使用原 `simulator/scripts/start.ps1`。重复构建与本步检查运行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check-basic-data.ps1`。

仍未完成/未验证：Qt 客户端真实 MQTT 收发、官方设备验证、Release 本轮构建及后续阶段业务。官方 PDF 未单独给出类型表这一事实保留；当前按用户指定约定实施，不再因旧的“无方案”状态隔离 P-003。P-001、P-002 的方案及范围没有改变。

### 2026-11-01：补充路线中遗漏的模块状态任务

用户指出通俗路线未说明何时更新网页中的旧版模块状态。核对实际文件后确认：历史技术备查提过 `RobotModuleStatus`，但本文件第 4 步没有明确功能组，属于路线漏项。

本次在六步总览、当前进度、第 1 步范围、第 4 步功能表及进度表中补充了明确安排：第 4 步先做“机器人模块状态与自检”，按 2027 协议同步更新客户端、模拟器和网页，逐项检查状态、实际报文、机器人对应关系及异常提示。第一步仍限定已列出的五类基础消息，第 2、3 步范围不变。

实际检查：核对了共用基础 schema、旧模块消息发布器、网页模块输入区和技术备查，确认模块程序尚未迁移；已检查本次文档差异及格式。本次只修正路线说明，没有实现模块功能或启动后续阶段，不新增规则/协议问题编号。模块状态继续记为“待迁移、未验证”；后续真正实施时须重新核对本地协议，完成相应程序修改及检查后再更新状态。

### 2026-11-02：完整需求分析、资料审计与规划（没有功能开发）

本次读取固定本地资料、两代代码及模拟器/网页/测试/配置，核对原路线和问题说明；在`docs/planning/`形成九份相互追踪的规划文档。审阅范围及未读资料见[01资料审计](01_Source_Audit.md)，源码证据及历史/本次检查区别见[05缺口分析](05_Current_Gap_Analysis.md)。没有修改客户端、模拟器、构建配置或原PDF，没有删除原文件，没有推进第2步。

按统一粒度共80需求：P0 34、P1 42、P2 4；4项已有小范围成果、19项部分完成、57项未实现。32种终端消息为9上行/23下行，另有UDP视频与第1章32硬件指令/9组子内容的适用边界；52历史功能、38规则条目都有需求去向。11阶段仍映射原六步；模块自检继续是第4步优先组，四项增强不作为比赛交付前置。

实际检查仅为静态：原文/源码调用链、字段号/类型/存在性、需求/任务/验收/阶段依赖/链接和文件指纹。没有重建、重跑功能检查、启动客户端或模拟器、重启Broker，也没有Release/实机验收；既有Debug/离线/网页结果保留其历史日期，不当成本轮通过。最终覆盖检查及未覆盖项见[当时的 08 文末](history/originals-2026-11-02/planning/08_Test_and_Acceptance.md.txt)。

涉及P-001/002/003：保留各自用户约定和限定实施状态。新增P-004单位/坐标基准、P-005限制来源与处理责任、P-006部分通用命令param、P-007操作端身份、P-009示例QoS差异；详[问题记录](09_Open_Questions.md)和[09索引](09_Open_Questions.md)。P009按正文最高1已有明确处理，其他问题只隔离受影响部分，不暂停整体。

怎样查看/应该看到什么：直接打开`docs/planning/02_Requirements.md`看统计和每条来源/现状/验收，打开06看顺序，07选下一小任务，08看通过条件。文档审阅不需要启动程序；原`./scripts/run.ps1 -SkipBuild -Mode simulation`启动方式保持，仍应看到内部心跳演示，不会因本次写计划变成外部模拟器数据。独立模拟器仍用原启动脚本，不需要先运行客户端。

下一项：按原第2步选择真实MQTT接收的首个小闭环，网页改血量能到Qt最小页面，并检查订阅就绪/缺数据/停止；用现有五类契约，不先铺正式UI、不提前做UDP或其他角色。完成后再记真实功能检查结果。
