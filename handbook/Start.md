# Windows 联调快速开始

完整解压到独立目录，保留 `RM27_Client.exe`、Qt 库、插件、`runtime`、`configs` 和 `release-manifest.json` 的相对位置。直接运行，无需安装 Qt、编译器、Python 或模拟器。先关闭占用同一编号或监听端口的客户端。

## 选席位

双击 `RM27_Client.exe` 使用内嵌正式配置，默认红方步兵 3。下表三个启动项都在发行目录。首次使用读取 `configs` 内的官方样例。若已有对应个人文件，优先使用个人文件。重装和指挥样例默认打开图传，均未登记操作许可。

| 启动项 | 席位与编号 | 正式样例 | 个人文件名 |
| --- | --- | --- | --- |
| `Start-infantry.cmd` | 步兵只读，红 3/4/5，蓝 103/104/105 | `infantry.official.example.json` | `local-infantry.json` |
| `Start-heavy.cmd` | 重装，红 1，蓝 101 | `heavy.official.example.json` | `local-heavy.json` |
| `Start-commander.cmd` | 指挥，红 6，蓝 106 | `commander.official.example.json` | `local-commander.json` |

1. 在 Windows 上按现场网络要求配置有线网卡。默认 MQTT 服务器为 `192.168.12.1:3333`，UDP 监听本机 `192.168.12.2:3334`。程序不会更改网卡。请检查本机地址、端口占用和允许的防火墙规则。
2. 如需换编号，将正式样例复制到同目录表中对应的个人文件，在副本修改 `mqtt.robotId`。例如蓝方重装的个人文件如下。文件保存为 UTF-8 JSON，不要加注释。
3. 按实际授权操作的席位还须核对[许可清单](../configs/Permissions.md)。授权按接入编号和具体操作登记。更换编号须重新核实授权，禁止跨席沿用清单。步兵不填许可。

```json
{
  "mode": "official",
  "seat": "heavy",
  "mqtt": { "robotId": 101 },
  "video": { "enabled": true }
}
```

## 连接后先看什么

- 在“运行信息”确认版本、模式、MQTT 地址、编号和自检结果。连接失败时保留错误或重连提示，客户端不会自动切到模拟数据。提示配置错误时修正文件并重启。
- 在“工作台”按[三席清单](Subscriptions.md)看订阅回执和实收状态，再看身份、比赛阶段与数据时效。按 F6 查看本机许可。只有实际获准且所有条件满足才能确认操作，结果以裁判系统和设备为准。
- 若显示“部分订阅就绪”，先查看被拒主题。其他获准主题可继续使用。重装从[装配](../configs/Permissions.md#重装装配)核对本次难度，指挥席从[哨兵控制方式](../configs/Permissions.md#哨兵控制方式)核对准备期与实收。MQTT 已确认只说明传输，不能凭此判断设备生效。
- MQTT 和 UDP 单独排查。能看到比赛数据却没有画面时，按本机 UDP 绑定、收包、组帧、解码、控件交付的顺序看运行信息。重装和指挥如不接图传，在个人配置写 `"video": { "enabled": false }`。步兵始终接收主图传。
- 窗口支持选择屏幕与全屏。显示器模式、实际 HDMI 输出、画面方向、设备控制权和现场限制要在对应席位核实。

## 切换连接和指定日志

个人副本仅改 `mode` 为 `simulation` 即可使用本地默认地址，MQTT 和 UDP 分别为 `127.0.0.1:3333` 和 `127.0.0.1:3334`。开发时另启模拟器，并匹配接入编号。改回 `official` 就恢复官方默认地址。若手动填写过 `mqtt.host`、`mqtt.port`、`video.bindAddress`、`video.port`，这些显式值优先，请一并核对或移除。切换后退出并重新打开同一程序即可。

也可在解压目录的 PowerShell 显式指定已准备好的文件和可写日志目录。这样启动时只认命令行给定的配置。

```powershell
.\RM27_Client.exe --config ".\configs\commander.official.example.json" --log-dir "$env:LOCALAPPDATA\RM27\field-logs"
```

默认日志在 `%LOCALAPPDATA%\RM27\RM27_Client\logs`，实际路径以运行信息为准。`--log-dir` 优先，其次是 `logging.directory`。配置内相对路径从配置文件目录算，命令行相对路径从工作目录算。单次启动的日志组含 `client-*.jsonl` 和可选同名 `.1`、`.2`，按记录中的 `part` 排序。每组上限 3 × 4 MiB。写入故障会提示，修复后重启客户端恢复记录。

“保存诊断快照”会替换日志目录中的 `link-snapshot.json`。需要查看短断流时点“采集并保存短段”，保持数据源运行约 5 秒。程序采 6 次，保存到同目录的 `link-series.json`，替换上一次短段。两份文件均只含链路状态，不含原始报文和画面。交给队友前先复制需要保留的文件，并核查日志和路径是否包含现场私有信息。只分享必要证据，切勿提交个人配置。

## 离线回退

每一版单独解压。提前保留已经过本队实机核实的稳定包、对应的个人配置和摘要。出问题时先停止数据源、关闭程序，留存故障版的日志和快照，再从稳定版的独立目录启动。对照 `release-manifest.json`、界面版本与日志 `build` 字段，复核席位、编号、权限和连接状态。不要在两个版本之间混拷 DLL 或插件。

本次交付供官方设备联调。代码已实现，实机待验证。正式授权、反馈归属、串口边界和未通过项见[交接与已知限制](Handoff.md)，自检结果只反映客户端可以观察到的状态。
