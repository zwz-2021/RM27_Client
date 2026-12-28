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
.\simulator\.venv\Scripts\python.exe -B -m simulator.server.main --local-broker --web-port 18000 --mqtt-port 13333
```

仅在单席独立协议检查中用 `-ExternalBroker` 指定外部 MQTT 和 `-CurrentRobotId` 指定接收方。外部 MQTT 缺少内置服务的分席路由、订阅统计及连接故障控制。

独立 Broker 的命令行选项仍可使用。`start.ps1 -BrokerOnly` 复用已有 MQTT，或用 Docker 启动本机 Broker。`check.ps1 -BrokerOnly -Runtime` 检查 Docker 与 MQTT。`stop.ps1 -KeepBroker` 保留单独启动的 Broker。默认分席 MQTT 随网页服务一同停止。
