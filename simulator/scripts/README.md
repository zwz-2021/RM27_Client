# RM27 模拟器脚本

[启动步骤、分席测试和故障恢复](../README.md)适用于正常客户端联调。从仓库根目录使用 PowerShell。

| 用途 | 命令 |
| --- | --- |
| 首次安装或更新依赖 | `.\simulator\scripts\start.ps1 -Install` |
| 启动本机网页与内置 MQTT | `.\simulator\scripts\start.ps1` |
| 检查运行中的服务 | `.\simulator\scripts\check.ps1 -Runtime` |
| 停止本工作区脚本启动的实例 | `.\simulator\scripts\stop.ps1` |

需要改端口时，启动和检查都传入相同的 `-WebPort` 和 `-MqttPort`。客户端在模拟环境高级设置里核对 MQTT 端口。请保留本机 `simulator/.runtime/` 的进程记录用于正常停止。里面有停止凭据，勿提交。

若工作区有其他正在使用的实例，可在另一组空闲端口前台运行，按 Ctrl+C 退出。

```powershell
.\simulator\.venv\Scripts\python.exe -B -m simulator.server.main --local-broker --web-port 18000 --mqtt-port 13333
```

仅在单席独立协议检查中用 `-ExternalBroker` 指定外部 MQTT 和 `-CurrentRobotId` 指定接收方。外部 MQTT 缺少内置服务的分席路由、订阅统计及连接故障控制。
