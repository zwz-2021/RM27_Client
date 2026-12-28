# RM27 Windows 客户端

本仓库用于 RMUC 2027 三席联调。下文说明已交付版本 `0.1.0+d71203228d7d`。双击独立包里的 `RM27_Client.exe` 即以红方步兵 3 启动，默认连官方 MQTT 服务器 `192.168.12.1:3333`，本机监听 `192.168.12.2:3334` 接收 UDP 图传。发行包自带 Qt、QML 和 FFmpeg，运行无需 Python、模拟器或开发工具。

**代码已实现，实机待验证。** 包内的工作台、运行信息和场地页供基础联调使用。实机授权、正式分发、长时稳定性等边界见[交接与已知限制](handbook/Handoff.md)。

当前源码已支持[程序内选机](docs/04_Development_Plan.md#单入口选机与席位权限)。启动后选择环境、阵营和连接对象，确认后才连接。步兵 1 和步兵 2 全程只读，重装和指挥按本席许可操作。本机联调请按[模拟器说明](simulator/README.md)连接。

| 任务 | 入口 |
| --- | --- |
| 第一次连接、切席位、查日志、回退 | [快速开始](handbook/Start.md) |
| 选用官方配置 | [步兵](configs/infantry.official.example.json) · [重装](configs/heavy.official.example.json) · [指挥](configs/commander.official.example.json) |
| 逐项核实操作权限 | [许可配置与手动操作](configs/Permissions.md) · [重装装配](configs/Permissions.md#重装装配) · [哨兵控制方式](configs/Permissions.md#哨兵控制方式) |
| 接正式 UI | [接收清单](handbook/Subscriptions.md) · [读数和图传](handbook/UiData.md) · [请求与结果](handbook/Operations.md) |
| 修改源码、干净构建、重新打包 | [构建说明](handbook/Build.md) · [组件来源](handbook/ThirdParty.md) |

## 同一程序切换连接

保留样例原件，在个人副本中切换 `mode` 并重启同一个 EXE。`official` 使用官方默认地址，`simulation` 使用本机模拟器的默认地址。显式配置的主机、监听地址及端口优先。两种连接共用 MQTT、协议、UDP 组帧、HEVC 解码、会话、业务判断、权限和 UI。独立的 `preview` 只提供内置演示心跳。

步兵只读，赛前性能选择也由官方端完成。重装和指挥需按实际授权分别登记操作，官方样例没有默认许可。席位和编号决定接收范围，画面布局、服务器地址和 MQTT 回执均不能授予操作权限。

### 可选的开发联调

当前源码配套的[RM27 模拟器](simulator/README.md)在本机启动一个网页和内置 MQTT。首次安装或更新依赖时执行第一行。第三行启动已构建的 Release 客户端。

```powershell
.\simulator\scripts\start.ps1 -Install
.\simulator\scripts\start.ps1
.\scripts\run.ps1 -Configuration Release -SkipBuild
```

打开[联测总览](http://127.0.0.1:8000/)。在当前源码构建的客户端选择「模拟」、阵营和对象，按需在「高级设置」中为重装或指挥[登记许可](configs/Permissions.md)，再连接。网页按接入编号显示可测项目。点「断开并重选」即可换机。

[测试清单](simulator/README.md#按席位核对)列出各席订阅、操作和实际反馈方法。图传可直接在网页启动动态测试图，需要带 `libx265` 的 FFmpeg。开发联调结束后运行 `.\simulator\scripts\stop.ps1`。

## 维护入口

- 从 [ClientApplication.cpp](apps/client/ClientApplication.cpp) 看对象创建和关闭顺序。业务流程由 [ClientSession](libs/application/ClientSession.h) 调度，展示层从 [ClientViewModel](libs/presentation/ClientViewModel.h) 接入。
- 协议从 [rm27_base.proto](libs/protocol/proto/rm27_base.proto) 和 [BasicCodec.h](libs/protocol/BasicCodec.h) 查起。网络接收、业务判断与展示在不同模块中维护。
- 现场应用的手册原件在 [docs/rules](docs/rules/)。本季以通信协议 V1.0.0（2026-10-29），比赛规则、制作规范及参赛手册 V1.0.0（2026-10-15）为依据。当前可交付操作和构建方法以本页所链手册及对应源码为准，历史规划不作为现场操作依据。
