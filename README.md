# RM27 Windows 客户端

本仓库用于 RMUC 2027 三席联调。下文说明已交付版本 `0.1.0+d71203228d7d`。双击独立包里的 `RM27_Client.exe` 即以红方步兵 3 启动，默认连官方 MQTT 服务器 `192.168.12.1:3333`，本机监听 `192.168.12.2:3334` 接收 UDP 图传。发行包自带 Qt、QML 和 FFmpeg，运行无需 Python、模拟器或开发工具。

**代码已实现，实机待验证。** 包内的工作台、运行信息和场地页供基础联调使用。实机授权、正式分发、长时稳定性等边界见[交接与已知限制](handbook/Handoff.md)。

**下一版计划。** [统一选机入口](docs/04_Development_Plan.md#单入口选机与席位权限)尚未实现。目标是启动后选择环境、阵营和连接对象，自动匹配席位，确认后才连接。步兵 1、步兵 2 全程只读，只有重装和指挥可执行本席获准的操作。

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

在独立的开发网络使用本机模拟器。以下命令从源码根目录运行，假定已按[构建说明](handbook/Build.md)在当前 PowerShell 终端设置工具链并生成客户端。使用发行包时把客户端路径替换成解压后的 EXE 即可。

开发机使用 Python 3.11 或更高版本。启动脚本会复用本机 `127.0.0.1:3333` 的 MQTT Broker，在该地址没有可用 Broker 时需要已启动的 Docker 和 Compose。首次安装时执行第一条，后续从第二条开始。

```powershell
.\simulator\scripts\start.ps1 -Install
.\simulator\scripts\start.ps1 -CurrentRobotId 3
.\build\client-release\bin\RM27_Client.exe --config .\configs\infantry.example.json
```

打开[本机控制台](http://127.0.0.1:8000/)，核对当前机器人编号和发布状态。在客户端查看工作台的订阅、实收身份、比赛状态和数据时效。未启用视频源时无画面属于预期。开发机已有 FFmpeg 和可用视频时，可以在启动模拟器时附加 `-VideoFile 'D:\samples\field.mp4'`。视频文件由开发者另备。

换席位先退出客户端并运行 `.\simulator\scripts\stop.ps1` 停止本次模拟服务。重装改用 `-CurrentRobotId 1` 和 `configs/heavy.example.json`，指挥用 `-CurrentRobotId 6` 和 `configs/commander.example.json`。需要图传时改选对应的 `*.video.example.json`。模拟器只在开发时替代服务器，输入和发布与正式设备隔离。

### 本地复现两项操作

在隔离的开发环境使用对应的模拟配置副本。保持 `mqtt.robotId` 与模拟器选席一致。在副本根对象添加下表的 `permissions`，通过 `--config` 打开该文件。模拟器的“MQTT 下行补充控制”独立编辑下行，发送请求不会代填结果。切回正式设备时务必重新核对实际授权。

| 任务 | 模拟配置副本中的许可示例 | 最短复现路径 |
| --- | --- | --- |
| 重装红 1 | `"permissions": {"robotId": 1, "actions": ["assembly"]}` | 本局比赛中，未暂停，本机在线、在场且存活。保存最高可选难度 1、核心初始位置、能量单元未放入。核实现场条件后开始一级。随后按[装配说明](configs/Permissions.md#重装装配)设置运动、到位及放入状态，核对确认或取消。 |
| 指挥红 6 | `"permissions": {"robotId": 6, "actions": ["sentryMode"]}` | 本局准备阶段且未暂停，主动选择半自动并确认。网页另存哨兵控制方式 1，查看“本机选择”和“实收”。实际来源、锁定与扣费仍须现场核实。 |

## 维护入口

- 从 [ClientApplication.cpp](apps/client/ClientApplication.cpp) 看对象创建和关闭顺序。业务流程由 [ClientSession](libs/application/ClientSession.h) 调度，展示层从 [ClientViewModel](libs/presentation/ClientViewModel.h) 接入。
- 协议从 [rm27_base.proto](libs/protocol/proto/rm27_base.proto) 和 [BasicCodec.h](libs/protocol/BasicCodec.h) 查起。网络接收、业务判断与展示在不同模块中维护。
- 现场应用的手册原件在 [docs/rules](docs/rules/)。本季以通信协议 V1.0.0（2026-10-29），比赛规则、制作规范及参赛手册 V1.0.0（2026-10-15）为依据。当前可交付操作和构建方法以本页所链手册及对应源码为准，历史规划不作为现场操作依据。
