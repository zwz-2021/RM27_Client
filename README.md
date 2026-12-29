# RM27 Windows 客户端

完整解压 Windows x64 发行包，双击 **RM27_Client.exe**。先选环境、阵营，再选重装、步兵 1、步兵 2 或指挥手。默认预选正式，点击「连接」之前不联网。换机点「断开并重选」。运行包自带 Qt、QML 和 FFmpeg，无需 Python、模拟器或开发工具。

**代码已实现，实机待验证。** 包内的工作台、运行信息和场地页供基础联调使用。实机授权、正式分发、长时稳定性等边界见[交接与已知限制](handbook/Handoff.md)。

| 任务 | 入口 |
| --- | --- |
| 第一次连接、核对编号、换机 | [选机表](handbook/Start.md#第一次连接) · [网络与设置](handbook/Start.md#网络与设置) · [断开并重选](handbook/Start.md#断开并重选) |
| 查日志和恢复旧版本 | [日志与诊断](handbook/Start.md#日志与诊断) · [离线回退](handbook/Start.md#离线回退) |
| 逐项核实操作权限 | [许可配置与手动操作](configs/Permissions.md) · [重装装配](configs/Permissions.md#重装装配) · [哨兵控制方式](configs/Permissions.md#哨兵控制方式) |
| 维护正式 UI | [接收清单](handbook/Subscriptions.md) · [读数和图传](handbook/UiData.md) · [请求与结果](handbook/Operations.md) |
| 修改源码、干净构建、重新打包 | [构建说明](handbook/Build.md) · [组件来源](handbook/ThirdParty.md) |

## 同一程序切换连接

正式连接官方设备，模拟连接本地开发服务。两种环境共用 MQTT、Protobuf、UDP 组帧、HEVC 解码、会话、业务判断、权限和 UI。正式连接失败不会回退到模拟。程序按[选机表](libs/domain/ConnectionTarget.h)确定编号和席位，每次重选都新建会话。

两台步兵全程只读，控车、赛前性能选择和机关激活均在官方端完成。重装和指挥按当前环境、编号逐项登记实际授权。发送前客户端还会复核本席身份、当局阶段和业务条件。三席均不提交底盘或发射机构性能。

### 可选的开发联调

配套的 [RM27 模拟器](simulator/README.md)在本机启动网页和内置 MQTT。开发机需 Python 3.11 或更高版本。首次安装或更新依赖时执行第一行。第三行适用于按[公共预设](handbook/Build.md)构建并设置了工具链的终端，也可以直接双击发行包里的客户端。

```powershell
.\simulator\scripts\start.ps1 -Install
.\simulator\scripts\start.ps1
.\build\client-release\bin\RM27_Client.exe
```

打开[联测总览](http://127.0.0.1:8000/)。在当前源码构建的客户端选择「模拟」、阵营和对象，按需在「高级设置」中为重装或指挥[登记许可](configs/Permissions.md)，再连接。网页按接入编号显示可测项目。点「断开并重选」即可换机。

[测试清单](simulator/README.md#按席位核对)列出各席订阅、操作和实际反馈方法。图传可直接在网页启动动态测试图，需要带 `libx265` 的 FFmpeg。开发联调结束后运行 `.\simulator\scripts\stop.ps1`。

### 本地复现两项操作

| 选机和模拟许可 | 操作与预期 |
| --- | --- |
| 模拟红方重装 1，登记「装配」 | 进入比赛，核实本机在线、在场、存活且未暂停。网页给出可选上限、核心初始位置和未放入状态。按[装配步骤](configs/Permissions.md#重装装配)选择本次难度并确认开始。查看请求中的操作和难度，再独立下发核心变化和事件 15，核对请求和实收。 |
| 模拟红方指挥手 6，登记「哨兵控制方式」 | 在三分钟准备阶段、自检开始前选自动或半自动并确认。核对网页只收到 `sentry_control`，分别为显式 0 或 1。另存同步样本，查看本机选择和实收。实际生效、来源和扣费待实机核对。 |

## 维护入口

- 从 [ClientApplication.cpp](apps/client/ClientApplication.cpp) 看对象创建和关闭顺序。[ConnectionPicker](apps/client/ConnectionPicker.h) 管选机，[ClientSession](libs/application/ClientSession.h) 调度业务流程，工作台从 [ClientViewModel](libs/presentation/ClientViewModel.h) 接入。
- 协议从 [rm27_base.proto](libs/protocol/proto/rm27_base.proto) 和 [BasicCodec.h](libs/protocol/BasicCodec.h) 查起。网络接收、业务判断与展示在不同模块中维护。
- 现场应用的手册原件在 [docs/rules](docs/rules/)。本季以通信协议 V1.0.0（2026-10-29），比赛规则、制作规范及参赛手册 V1.0.0（2026-10-15）为依据。当前可交付操作和构建方法以本页所链手册及对应源码为准，历史规划不作为现场操作依据。
