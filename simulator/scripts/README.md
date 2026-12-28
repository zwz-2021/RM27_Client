# RM27 模拟器脚本

[启动步骤、分席测试和故障恢复](../README.md)适用于正常客户端联调。从仓库根目录使用 PowerShell。

| 用途 | 命令 |
| --- | --- |
| 首次安装或更新依赖 | `.\simulator\scripts\start.ps1 -Install` |
| 检查 Python、网页资源及可选的 FFmpeg | `.\simulator\scripts\check.ps1` |
| 启动本机网页与内置 MQTT | `.\simulator\scripts\start.ps1` |
| 检查运行中的服务 | `.\simulator\scripts\check.ps1 -Runtime` |
| 停止本工作区脚本启动的实例 | `.\simulator\scripts\stop.ps1` |

启动后在[联测总览](http://127.0.0.1:8000/)选择测试内容。[图传与字节](../README.md#图传与恢复)可以启停动态测试图或自有视频。启动脚本不会另开视频发送进程。只做离线图传检查时，可在前台单独执行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_sender "D:\video\test.mp4" 127.0.0.1 3334`，按 Ctrl+C 停止。同一 UDP 目的地址和端口只用一个发送源。

需要改端口时，启动和检查都传入相同的 `-WebPort` 和 `-MqttPort`。客户端在模拟环境高级设置里核对 MQTT 端口。请保留本机 `simulator/.runtime/` 的进程记录用于正常停止。里面有停止凭据，勿提交。

若工作区有其他正在使用的实例，可在另一组空闲端口前台运行，按 Ctrl+C 退出。

```powershell
.\simulator\.venv\Scripts\python.exe -B -m simulator.server.main --local-broker --web-port 18000 --mqtt-port 23333
```

## 独立 Broker

日常联调用内置分席 MQTT，客户端保持 `127.0.0.1:3333`。若旧容器 `rm27-simulator-broker-1` 仍映射到这个端口，先在 Docker Desktop 核对所属项目，确认无人使用后停止该容器。再从 VS Code 启动模拟器即可。

只做单席协议检查时，独立 Broker 在本机默认用 `127.0.0.1:13333`。远端默认端口仍为 `3333`，显式传入的 `-MqttPort` 优先。外部 MQTT 不提供分席路由、订阅统计和连接故障控制。

- `start.ps1 -BrokerOnly` 复用已在线的 MQTT 服务，或用 Docker 启动本项目的 Mosquitto。`check.ps1 -BrokerOnly -Runtime` 检查 Docker 与 MQTT。
- `start.ps1 -ExternalBroker -CurrentRobotId 3` 让网页通过独立 Broker 向红方步兵 1 发送数据。客户端的模拟 MQTT 端口需与独立 Broker 一致。
- `stop.ps1` 会停止脚本新建或从停止状态启动的容器，保留原本在线的服务。需要保留本次启动的独立 Broker 时用 `stop.ps1 -KeepBroker`。
