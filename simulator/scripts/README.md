# 模拟器与 Qt 客户端手动联测

## 手测重装模块安装成功通知（T-025）

在仓库根目录打开两个 PowerShell。准备本机 3333 端口的 MQTT Broker，或打开 Docker Desktop。已有用旧代码启动的模拟器时，先用 `.\simulator\scripts\stop.ps1` 停止。首次缺依赖时执行 `.\simulator\scripts\start.ps1 -Install`。

```powershell
# 窗口一：启动红 3 模拟器
.\simulator\scripts\start.ps1 -CurrentRobotId 3
# 窗口二：构建并启动步兵客户端
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，保持自动演示关闭。等 Qt 工作台显示“订阅就绪”和 ID 3。
2. 找到网页的“全局事件通知”，选择 **42 mm 已安装**（事件 16），点“触发一次事件”。网页应显示已提交本局事件 16。在 Qt 工作台向下滚动到赛事通知，“最近一次重装安装 42 mm 模块”和本局历史末行应显示 **重装机器人成功安装模块化 42 mm 发射机构**。记录中没有阵营或机器人编号。
3. 另发一条装配结果，再发数条不同通知，检查历史始终最多五条。安装成功通知移出历史后，独立最近值仍保留。每次等待网页回执和 Qt 更新后再发下一条。
4. 在“局次与流程”应用另一局。旧通知和历史应清空，等新一局同步后重新触发，历史应只显示新通知。可停掉本轮专用的 Broker，再点触发，网页应提示失败。恢复 Broker，等待客户端订阅、身份和局次重新就绪，再点即可重试。
5. 复测蓝方时，关闭 Qt，将网页当前机器人切换到蓝 103，再用单独配置启动。以下示例使用新配置名，如该文件已存在，请换一个名字。

```powershell
$blueInfantry = Get-Content -Raw configs/infantry.example.json | ConvertFrom-Json
$blueInfantry.mqtt.robotId = 103
$blueInfantry | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 configs/local-infantry-blue-install.json
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/local-infantry-blue-install.json
```

等工作台匹配 ID 103 后重复步骤 2–4，应看到相同文字。测试完关闭 Qt，运行 `.\simulator\scripts\stop.ps1` 停止本轮启动的模拟器。自动复验入口为 `.\simulator\.venv\Scripts\python.exe tests/check_module_installation.py --configuration Release`，依赖、Edge 及 `playwright-core` 准备方式见[启动指南](../../docs/planning/12_Build_and_Run.md)。

## 手测对方基地护甲展开通知（T-025）

在仓库根目录打开两个 PowerShell。先打开 Docker Desktop（或准备本机3333端口的 Broker）。有旧模拟器时先运行 `.\simulator\scripts\stop.ps1`；首次缺依赖可先运行 `start.ps1 -Install`。

```powershell
# 窗口一：红方3号模拟器
.\simulator\scripts\start.ps1 -CurrentRobotId 3
# 窗口二：构建并启动步兵客户端
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，确认当前机器人红3，自动演示关闭。等Qt工作台显示订阅就绪和ID3。
2. 网页“基地血量与护甲通知”选**蓝方**，点“无100%防御增益 护甲未展开”，再点“无100%防御增益 护甲展开”。网页提示已提交；Qt“最近一次对方基地护甲展开”和本局历史末行都应显示**蓝方基地护甲展开**。
3. 再点展开，应提示已展开、未重复发送，历史不增加。改选红方并展开，不应产生对方通知。选回蓝方，先未展开再展开，会新增一条；这是人工模拟新变化，没有自动推演赛事条件。
4. 在“全局事件通知”另发一条基地阵地控制变化。Qt应分别保留护甲展开和基地阵地变化。连续发送其他已支持通知超过五条，历史最多五行，护甲独立最近值仍在。护甲按钮不会修改基地血量或阵地控制。
5. 在“局次与流程”应用另一局，Qt应清空上一局通知；重新展开对方基地后只显示新局记录。可临时在Docker Desktop停止本次Broker，再从未展开状态尝试展开，网页应失败、状态不提交；重启Broker，等待身份和局次同步后再次展开应成功。操作前后始终使用同一席位。
6. 复测蓝席：关闭红席Qt，将网页切换蓝103。复制配置并只改机器人编号：

```powershell
$blueInfantry = Get-Content -Raw configs/infantry.example.json | ConvertFrom-Json
$blueInfantry.mqtt.robotId = 103
$blueInfantry | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 configs/local-infantry-blue.json
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/local-infantry-blue.json
```

等ID103出现后选择**红方基地**重复步骤2–5，应显示“红方基地护甲展开”。如已有同名个人配置，请保留原配置并另选文件名。

关闭Qt窗口，运行 `.\simulator\scripts\stop.ps1` 停止本次模拟器。自动检查入口：`.\simulator\.venv\Scripts\python.exe tests/check_base_armor.py --configuration Release`，需要测试依赖、Edge及可加载 `playwright-core` 的Node，准备方法见[启动指南](../../docs/planning/12_Build_and_Run.md)。该检查自行启动和回收临时服务，含两席、受控失败重试、坏包、断线和停止；不使用官方设备。

## 手测重装进入强制退出缓冲通知（T-025）

在仓库根目录打开两个 PowerShell。首次使用先运行 `.\simulator\scripts\start.ps1 -Install`。准备本机 3333 端口的 MQTT Broker，或打开 Docker Desktop，让启动脚本创建 Broker；旧模拟器仍在运行时，先用 `stop.ps1` 停止后再启动新版本。

```powershell
# 窗口一：启动红方 3 号模拟器
.\simulator\scripts\start.ps1 -CurrentRobotId 3
# 窗口二：构建并启动步兵客户端
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，顶栏选红 3，保持自动赛事演示停止。等 Qt 显示“订阅就绪”和 ID 3。在工作台向下找到“最近一次进入强制退出缓冲期”“最近一次装配结果”及本局最近五条通知。
2. 在网页“全局事件通知”选择“重装战亡临时激活，进入强制退出缓冲期”。不需要填写参数，点“触发一次事件”。网页应提示第几局已提交事件 14，Qt 独立通知栏和历史末行都应显示同一句话。
3. 选择“装配结果通知”，结果选“缓冲期到期，装配流程强制结束”，再触发一次。历史应先显示进入缓冲，再显示到期；独立进入通知仍保留，最近装配结果变成到期。它们是收到的历史通知，界面不会自行倒计时，也不会控制机器人。
4. 再发送六条其他有效通知。历史只保留最后五条，独立进入通知仍可查看。在“局次与流程”选择另一局并“应用局次”，等 Qt 局次更新，两项最近通知及历史应清空为“未收到”。再次发送事件 14，应只出现新局这一条。
5. 停止客户端接收或关闭窗口后重开，旧通知应清空，需重新触发。要测蓝方，关闭红方窗口，网页顶栏改选蓝 103，运行以下命令后重复步骤 2–4；通知不应凭接收席位添上“红方”或“蓝方”。

```powershell
# 仅首次建立蓝方个人配置，已有文件保留
if (!(Test-Path configs/local-infantry-blue.json)) {
    $blueConfig = Get-Content configs/infantry.example.json -Raw | ConvertFrom-Json
    $blueConfig.mqtt.robotId = 103
    $blueConfig | ConvertTo-Json -Depth 8 | Set-Content configs/local-infantry-blue.json -Encoding UTF8
}
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/local-infantry-blue.json
# 测完关闭 Qt，再停止本次模拟器
.\simulator\scripts\stop.ps1
```

自动复验沿用 `tests/check_outpost_stopped.py --configuration Release --browser`，依赖安装和 Node 环境见[启动指南](../../docs/planning/12_Build_and_Run.md)。官方席位分发和机器人实际撤离需现场验证。

## 手测步兵装配结果通知（T-025）

在项目根目录打开两个 PowerShell。首次安装模拟器依赖可执行 `.\simulator\scripts\start.ps1 -Install`。启动模拟器前准备好本机 3333 端口的 MQTT Broker，或启动 Docker Desktop 让脚本创建 Broker。

```powershell
# 窗口一：启动红方 3 号模拟器
.\simulator\scripts\start.ps1 -CurrentRobotId 3

# 窗口二：构建并启动步兵客户端
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，确认顶栏为红 3，保持自动赛事演示停止。等 Qt 显示“订阅就绪”和 ID 3。在工作台向下找到“最近一次装配结果”和“本局比赛通知（最近 5 条，旧到新）”。要从空记录开始，可在网页“局次与流程”选择另一局，点“应用局次”，等窗口显示新局。
2. 在网页“全局事件通知”选择“装配结果通知”，在“装配结果”选择“成功”，点“触发一次事件”。网页应提示已提交，Qt 最近值和历史末行应同时显示 **装配结果 · 成功**。
3. 改选“超时”再触发一次。最近值应变为 **装配结果 · 超时**，历史中“成功”在前、“超时”在后。再选“完成装配但结算时未检测到有能量单元”并触发，核对窗口是否显示完整原因。
4. 再换一局。等局次同步后，最近值和历史都应显示“未收到”。再发一次“超时”，本局应只出现这一条。蓝席可在关闭红席客户端后，将网页切到蓝 103，再按[蓝席配置步骤](#手测对方前哨站停转通知t-025)启动蓝方客户端复测。
5. 关闭 Qt，用 `.\simulator\scripts\stop.ps1` 停止本次模拟器。已安装项目测试依赖、Edge 和可加载 `playwright-core` 的 Node 时，可用 `.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser` 自动复查红蓝两席、九种原因和异常报文。

## 手测步兵比赛淘汰通知（T-025）

在仓库根目录打开两个 PowerShell。首次使用模拟器可先运行 `.\simulator\scripts\start.ps1 -Install` 安装依赖。正常启动会使用本机 3333 端口的 Broker，或用 Docker Desktop 启动项目配套的 Broker。若本仓库的旧服务正在运行，先用 `.\simulator\scripts\stop.ps1` 停止旧版本。

```powershell
# 窗口一
.\simulator\scripts\start.ps1 -CurrentRobotId 3
# 窗口二（构建并打开 Release 客户端）
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，顶栏选红 3，保持自动赛事演示停止。等 Qt 工作台显示“订阅就绪”和 ID 3。向下找到“最近一次比赛淘汰”和“本局比赛通知（最近 5 条，旧到新）”。
2. 在网页“全局事件通知”选择“比赛淘汰通知”。“被淘汰方”选红方重装（1），“淘汰方”选蓝方重装（101），点“触发一次事件”。网页回执应含 `1,101`，Qt 的最近一次淘汰和历史末行都应显示**蓝方重装（101）淘汰红方重装（1）**。
3. 将任意一栏改回“请选择”，再点触发。网页应提示“请分别选择被淘汰方和淘汰方”，Qt 仍保留上一条。随后交换两个编号再触发，回执应含 `101,1`，历史末行应变为**红方重装（1）淘汰蓝方重装（101）**。
4. 在网页“局次与流程”选另一局并点“应用局次”。等 Qt 显示新局，两栏都应显示“未收到”。再触发一次，本局只出现新的一条。要复测蓝席，可关闭红席客户端，在网页改选蓝 103，按[蓝席配置示例](#手测对方前哨站停转通知t-025)启动客户端。等 ID 103 出现后重复上述操作，两方身份的顺序应与红席相同。
5. 关闭客户端，用 `.\simulator\scripts\stop.ps1` 停止刚启动的服务。有测试依赖、Edge 和可加载 `playwright-core` 的 Node 时，可用 `.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser` 自动复查两席、坏包、重连和五条历史。

## 手测大机关成绩首次提交失败后改分重试（T-025）

在仓库根目录打开两个 PowerShell。首次使用时运行 `.\simulator\scripts\start.ps1 -Install` 和 `.\simulator\.venv\Scripts\python.exe -m pip install -e '.\simulator[test]'`。

1. 在第一个窗口运行下行命令，打开它打印的模拟器网页。在第二个窗口运行它打印的 `run.ps1` 命令。该命令会读取本次临时配置，启动红 3 步兵客户端。等工作台显示“订阅就绪”和 ID 3。

   ```powershell
   .\simulator\.venv\Scripts\python.exe tests/manual_rune_retry.py --fail-at score
   ```

2. 在网页“能量机关控制区”选红方、大能量机关，点“能量机关激活”。填 **8 臂、8.5 环**，点“能量机关完成激活”。网页应提示“成绩未提交（事件 3），激活通知未发送（事件 4），可修改成绩后重试”。Qt 的本局历史、最近一次大机关成绩和最近一次激活都应继续显示“未收到”。
3. 直接改为 **10 臂、9.6 环**，点完成。网页应提示“已完成激活并提交事件 3、4”。工作台历史应依次新增“激活灯臂数 10 · 平均环数 9.6”和“大能量机关已激活”，两栏最近值也应对应这次成绩和激活。再点一次完成，网页应提示“机关已处于已激活状态”，历史仍只有两行。
4. 要检查已有成绩时的失败表现，在第一个窗口输入 `r` 并回车，再点“能量机关激活”，填 **8 臂、8.5 环** 并点完成。网页应再次提示成绩未提交，工作台仍保留上次 **10 臂、9.6 环** 和原来两条通知。
5. 关闭 Qt，在第一个窗口直接回车。脚本会关闭本次网页及 MQTT 服务，删除临时客户端配置。

## 手测大机关成绩已发送时补发激活通知（T-025）

在仓库根目录打开两个 PowerShell 窗口。首次使用时，先运行 `.\simulator\scripts\start.ps1 -Install`，再运行 `.\simulator\.venv\Scripts\python.exe -m pip install -e '.\simulator[test]'` 安装测试用 Broker。

1. 在第一个窗口运行下行命令。它会在本机临时端口启动模拟器网页和 Broker，并设置一次“大机关激活通知提交失败”。打开终端打印的网页地址，在第二个窗口执行它打印的 `run.ps1` 命令，启动红 3 步兵客户端。等 Qt 工作台显示“订阅就绪”和 ID 3。

   ```powershell
   .\simulator\.venv\Scripts\python.exe tests/manual_rune_retry.py
   ```

2. 在网页“能量机关控制区”选红方、大能量机关，点“能量机关激活”。输入 **7** 臂、**8.25** 环，点“能量机关完成激活”。网页应提示事件 3 已提交、事件 4 未提交，并给出原成绩。工作台最近五条通知中应只有成绩。
3. 改填 **8.5** 环，再点完成。网页应提示按原值补发，工作台仍只有原成绩。恢复 **7 / 8.25** 并点完成，网页应提示“已按原成绩补发事件 4”。工作台应恰好有两行，依次为成绩和“大能量机关已激活”。
4. 再点“能量机关激活”开始新一次，填相同成绩并完成。工作台应依次显示**成绩、激活、成绩、激活**。
5. 检查换局时，在第一个终端输入 `r` 并回车，再开始一次大机关并完成，等网页提示部分失败。用网页“局次与流程”切换到另一局并应用。等 Qt 局次更新、历史显示“未收到”后，直接点完成应被拒绝。重新开始大机关并完成，新局应只有新成绩、激活两行。
6. 关闭 Qt，在第一个窗口直接回车结束。脚本会停止本次网页、Broker，并删除临时客户端配置。

平时联测在第一个窗口运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`，第二个窗口运行 `.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json`。默认网页为 [127.0.0.1:8000](http://127.0.0.1:8000)，正常完成时会连续显示成绩、激活。结束后关闭客户端，用 `.\simulator\scripts\stop.ps1` 停止本次服务。[历史顺序和淘汰手测](#手测大能量机关成功激活结果t-025)

已有 Release 构建、Edge、Node 且 Node 能加载 `playwright-core` 时，可运行双席自动复验。它会另选端口，记录每次操作的网页回执、实际报文和 Qt 历史行。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_rune_retry.py --configuration Release
```

## 手测能量机关加入本局通知历史（T-025）

在仓库根目录打开两个 PowerShell 窗口。首次使用时先运行 `.\simulator\scripts\start.ps1 -Install` 安装模拟器依赖。本机已有 3333 端口的 MQTT Broker 时脚本会复用它。需要项目自带的 Broker 时先启动 Docker Desktop。

第一个窗口启动红 3 模拟器，第二个窗口启动步兵客户端。

```powershell
# 窗口一
.\simulator\scripts\start.ps1 -CurrentRobotId 3
# 窗口二
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

打开[模拟器网页](http://127.0.0.1:8000)，确认顶部是红 3，保持自动赛事演示停止。Qt 的“工作台”应显示“订阅就绪”和 ID 3。找到“本局比赛通知（最近 5 条，旧到新）”和“最近一次能量机关激活”。要从空列表开始，可在网页“局次与流程”选择另一局，点“应用局次”，等工作台同步局次并显示“未收到”。

在网页的“全局事件通知”按下表操作。每次点“触发一次事件”，等网页回执和工作台末行更新后再发下一条。

| 步骤 | 网页选择 | 工作台新增的一行 |
| --- | --- | --- |
| 1 | 能量机关已激活、小能量机关 | 小能量机关已激活 |
| 2 | 红方基地阵地、红方完全控制 | 红方基地阵地 · 红方完全控制 |
| 3 | 能量机关已激活、大能量机关 | 大能量机关已激活 |
| 4 | 蓝方前哨阵地、红方完全控制 | 蓝方前哨阵地 · 红方完全控制 |
| 5 | 前哨站被摧毁、红方前哨站 | 红方前哨站被摧毁 |
| 6 | 蓝方基地阵地、红方临时控制 | 蓝方基地阵地 · 红方临时控制 |

第六次点击后，历史从上往下应是第 2 至 6 行。“最近一次能量机关激活”仍应显示第 3 行的大机关。继续依次触发第 2、4、5、6、2 项。此时五行都是基地或前哨通知，独立的激活栏仍应显示“大能量机关已激活”。

切换到另一局并应用，等工作台的历史和激活栏都显示“未收到”。再触发第 1 项，新局应只有“小能量机关已激活”一行。要复测蓝席，关闭红席客户端，在网页切到蓝 103 和新局，运行[蓝席配置命令](#手测对方前哨站停转通知t-025)，确认 Qt 显示 ID 103 后重复上表。两席的五行文字应一致。

关闭 Qt 窗口。若模拟器由本次启动，执行 `.\simulator\scripts\stop.ps1`。自动复验（含坏包、身份错配和断线重连）使用独立端口，需 Release 构建、Edge 及 Node 可加载的 `playwright-core`。首次跑自动复验时，执行下面第一行安装测试依赖。

```powershell
.\simulator\.venv\Scripts\python.exe -m pip install -e '.\simulator[test]'
.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser
```

<a id="手测本局前哨站通知历史t-025"></a>

<a id="手测本局前哨通知历史t-025"></a>

## 手测本局前哨与基地通知历史（T-025）

在项目根目录打开两个 PowerShell 窗口。首次安装模拟器依赖时先执行 `.\simulator\scripts\start.ps1 -Install`。若用项目附带的 Broker，先启动 Docker Desktop。

在第一个窗口启动红方 3 号模拟器。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

在第二个窗口构建并启动步兵客户端。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

打开[模拟器网页](http://127.0.0.1:8000)，确认顶部选中红 3，并保持自动赛事演示停止。等 Qt 工作台显示“订阅就绪”和身份 ID 3。找到“本局比赛通知（最近 5 条，旧到新）”。新局初始显示“未收到”。重复手测时可在“局次与流程”选另一局，点“应用局次”，等客户端显示新局次。

在网页的“全局事件通知”依次选择下表各项，每次点“触发一次事件”。等网页给出回执，核对工作台末行，再发下一条。

| 步骤 | 网页选择 | 工作台新增的一行 |
| --- | --- | --- |
| 1 | 红方基地阵地、红方完全控制 | 红方基地阵地 · 红方完全控制 |
| 2 | 前哨站被摧毁、红方前哨站 | 红方前哨站被摧毁 |
| 3 | 蓝方基地阵地、红方临时控制 | 蓝方基地阵地 · 红方临时控制 |
| 4 | 蓝方前哨阵地、红方完全控制 | 蓝方前哨阵地 · 红方完全控制 |
| 5 | 蓝方基地阵地、蓝方完全控制 | 蓝方基地阵地 · 蓝方完全控制 |
| 6 | 红方基地阵地、蓝方临时控制 | 红方基地阵地 · 蓝方临时控制 |

第 6 条到达后，列表应自上而下显示第 2–6 条。“最近一次基地阵地控制变化”显示第 6 条，“最近一次前哨阵地控制变化”显示第 4 条。继续交替触发五次红、蓝前哨阵地变化，五行就都成了前哨通知，独立的最近基地变化仍显示第 6 条。

在“局次与流程”切到另一局，点“应用局次”。等局次同步后，历史和最近基地变化均应显示“未收到”。再发送第 3 条，新局列表应只有这一行。蓝方复测时，关闭红席客户端，在网页顶部选择蓝 103 并切到新局。运行[下节第 4 步的蓝席配置命令](#手测对方前哨站停转通知t-025)，等窗口显示 ID 103 和空历史，直接从上表第 1 步开始。两席看到的基地颜色和控制方应相同。

关闭 Qt 窗口。若模拟器由这次手测启动，运行 `.\simulator\scripts\stop.ps1`。启动时若提示复用了已有的 Broker，停止脚本会保留它。

已有 Release 构建、模拟器测试依赖、Edge 和可供 Node 加载的 `playwright-core` 时，下面的专项会启动独立端口，复验真实网页、MQTT 报文及 Qt 窗口，包括网页无法直接制造的坏包和断线场景。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser
```

## 手测对方前哨站停转通知（T-025）

在项目根目录打开两个 PowerShell 窗口。首次安装模拟器依赖时先运行 `.\simulator\scripts\start.ps1 -Install`。若使用项目附带的 MQTT Broker，先启动 Docker Desktop。已有本地 Broker 时可直接复用。

第一个窗口启动红方 3 号模拟器。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

第二个窗口构建并启动步兵客户端。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，确认顶部是红 3。Qt 工作台应显示“订阅就绪”、身份 ID 3，“最近一次对方前哨站停转”应为“未收到”。
2. 在网页的“前哨站血量”选择红方，点“前哨站停转”。网页会提示己方已停转，Qt 仍显示“未收到”。选蓝方再点一次，Qt 应显示 **蓝方前哨站停转**。保持蓝方再点一次，网页会提示已经停转。
3. 在“全局事件通知”选择“前哨站被摧毁”和红方前哨，点“触发一次事件”。工作台应同时保留 **红方前哨站被摧毁** 和 **蓝方前哨站停转**。在“局次与流程”选另一局，点“应用局次”，这两条通知都应回到“未收到”。等新局状态同步，可再对蓝方点一次停转。
4. 要看蓝方视角，关闭客户端，在网页顶部选蓝 103，并切到一个新局。在第二个窗口执行下方命令。命令从示例生成一份本地配置。等 Qt 显示 ID 103 后，对红方前哨点停转，应显示 **红方前哨站停转**。

```powershell
$blue = Get-Content -Raw -Encoding UTF8 configs/infantry.example.json | ConvertFrom-Json
$blue.mqtt.robotId = 103
$blueConfig = Join-Path (Get-Location) 'configs/local-infantry-103.json'
[IO.File]::WriteAllText($blueConfig, ($blue | ConvertTo-Json -Depth 8))
.\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile $blueConfig
```

5. 关闭客户端。如果模拟器由这次手测启动，运行 `.\simulator\scripts\stop.ps1`。

已有 Release 构建、模拟器测试依赖、Edge 和可供 Node 加载的 `playwright-core` 时，可自动复验两席的网页操作、实际 MQTT 报文、换局与重连。脚本自行分配临时端口。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser
```

## 手测前哨站被摧毁通知（T-025）

在项目根目录打开两个 PowerShell 窗口。模拟器可复用本机 MQTT Broker，使用项目提供的 Broker 时先启动 Docker Desktop。首次安装依赖时，先运行 `.\simulator\scripts\start.ps1 -Install`，待安装结束后再运行下方启动命令。

第一个窗口启动红 3 模拟器。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

第二个窗口构建并启动步兵客户端。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，确认顶栏为红 3。Qt 工作台应显示“订阅就绪”和 ID 3。“最近一次前哨站被摧毁”在新会话显示“未收到”。
2. 在网页前哨站血量区选红方，点“满血”后点“摧毁”。网页血量从 1000 变为 0，Qt 显示“红方前哨站被摧毁”。在零血量时再点“摧毁”，查看网页回执。切到蓝方，点“满血”和“摧毁”，Qt 应更新为“蓝方前哨站被摧毁”。
3. 在网页“全局事件通知”选“红方前哨阵地”和“蓝方临时控制”，点“触发一次事件”。Qt 应同时保留蓝方前哨站被摧毁和红方阵地由蓝方临时控制两条记录。
4. 在网页“局次与流程”切到另一局，点“应用局次”。这两行应回到“未收到”。关闭 Qt 窗口。若模拟器是本次启动的，运行 `.\simulator\scripts\stop.ps1`。

要单独手测自动触发，可重新打开红 3 会话，在网页“一键赛事演示”选“快速演示 · 90 秒”，保留“血量变化”和“赛事事件”，点“一键开始”。进入比赛后段，蓝方前哨站归零，Qt 应显示“蓝方前哨站被摧毁”。默认实时速度跑完约 90 秒，也可在网页选择 2×。

已有 Release 构建、Edge 和可供 Node 加载的 `playwright-core` 时，可用专项检查抓取实际报文，并核对重复点击、坏包、断线和换局。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_outpost_event.py --configuration Release --browser
```

## 手测大能量机关成功激活结果（T-025）

在仓库根目录打开两个 PowerShell 窗口。首次安装模拟器时先运行 `.\simulator\scripts\start.ps1 -Install`。若需使用项目提供的 MQTT Broker，先启动 Docker Desktop。

第一个窗口启动红 3 模拟器。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

第二个窗口构建并启动步兵客户端。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，选红 3，保持自动赛事演示停止。Qt 工作台显示“订阅就绪”和 ID 3 后，找到本局最近五条通知、最近一次能量机关激活、最近一次大能量机关成功激活结果。从空历史开始。需要清空时，在网页“局次与流程”选择另一局，点“应用局次”，等工作台显示新局次和“未收到”。
2. 网页“能量机关控制区”选红方和“大能量机关”，点“能量机关激活”。输入灯臂数 **7**、平均环数 **8.25**。仅编辑时历史仍为空。点“能量机关完成激活”，历史从上到下应出现 **激活灯臂数 7 · 平均环数 8.25**、**大能量机关已激活**。独立的成绩栏和激活栏各显示对应一行。再点一次完成，网页应提示机关已激活，历史仍为两条。
3. 切到“小能量机关”，点激活、完成。这次历史只追加 **小能量机关已激活**，大机关成绩仍为 **7 / 8.25**。再开始一次大机关激活，输入 7 臂、**10.01** 环并点完成。网页应提示平均环数范围是 1 至 10，工作台应保留原来的三条和成绩。
4. 在“全局事件通知”依次发送三条，每次点“触发一次事件”并等工作台更新。选 **红方基地阵地 / 红方完全控制**、**蓝方前哨阵地 / 红方完全控制**、**蓝方基地阵地 / 红方临时控制**。此时共收到六条，历史从上到下应是大机关已激活、小机关已激活、红方基地、蓝方前哨、蓝方基地。第一条成绩已移出历史，独立成绩栏仍显示 **7 / 8.25**。
5. 在“局次与流程”切换局次并应用。等历史、成绩和激活都显示“未收到”，再按第 2 步完成一次大机关，改填 **10** 臂、**9.6** 环。新局应只有新成绩和大机关已激活两条。复测蓝方时关闭红席客户端，网页选蓝 103 并切到新局，按[蓝席配置命令](#手测对方前哨站停转通知t-025)打开客户端。等工作台显示 ID 103，机关控制区选蓝方，重复第 2–5 步。
6. 关闭客户端。若模拟器由本次手测启动，在第一个窗口运行 `.\simulator\scripts\stop.ps1`。

已有 Release 构建、Edge 和 Node 可加载的 `playwright-core` 时，下面两项分别复验两席的五条历史，以及红席的编辑、重复完成和错误输入。专项自行分配临时端口。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_outpost_stopped.py --configuration Release --browser
.\simulator\.venv\Scripts\python.exe tests/check_outpost_event.py --configuration Release --browser
```

## 手测能量机关已激活通知（T-025）

在仓库根目录打开两个 PowerShell 窗口。首次安装模拟器时先运行 `.\simulator\scripts\start.ps1 -Install`。启动时脚本会复用本机 3333 端口上的 MQTT Broker；使用项目自带的 Mosquitto 容器需要先启动 Docker Desktop。

在第一个窗口启动红 3 步兵的模拟器。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

在第二个窗口构建并启动客户端。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)。客户端进入“工作台”，等到“订阅就绪”且身份为 ID 3，向下找到“最近一次能量机关激活”。新会话应显示“未收到”。
2. 在网页“全局事件通知”选择“能量机关已激活”，机关大小选“小能量机关”，点“触发一次事件”。网页显示本局的提交结果，工作台显示 **小能量机关已激活**。再选“大能量机关”触发一次，同一行应更新为 **大能量机关已激活**。
3. 在同一表单分别触发一条前哨和一条基地通知。工作台应同时显示三类通知。停留 4 秒，仍能看到大能量机关那一条。
4. 在网页“局次与流程”切到另一局，点“应用局次”。三行都应回到“未收到”。重新触发小机关即可看到本局的新通知。客户端点“停止”再点“启动数据源”，重新匹配身份后也应等待新通知。
5. 测完关闭客户端，在第一个窗口运行 `.\simulator\scripts\stop.ps1`。外部已有的 Broker 继续由启动它的人管理。

自动复验使用独立端口。已有 Release 构建时可运行下方命令。如已安装 Edge 且 Node 能加载 `playwright-core`，在命令末尾加 `--browser` 即可实际操作网页。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_outpost_event.py --configuration Release
```

<a id="手测前哨阵地控制变化t-025"></a>

## 手测前哨与基地阵地控制变化（T-025）

在仓库根目录打开两个 PowerShell 窗口。本机需要可用的 MQTT Broker，默认端口为 3333。使用项目自带的 Mosquitto 容器时先启动 Docker Desktop。首次安装先单独运行 `.\simulator\scripts\start.ps1 -Install`，安装结束后再执行下方启动命令。

第一个窗口启动模拟器，选择红 3 步兵。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

第二个窗口启动步兵客户端。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，在客户端“工作台”确认订阅就绪、身份为 ID 3。向下找到最近一次前哨和基地阵地控制变化，首次收到通知前两行均为“未收到”。
2. 网页找到“全局事件通知”，选择“红方前哨阵地”和“蓝方临时控制”，点“触发一次事件”。查看网页的提交回执和客户端前哨行。接着按下表逐行选择基地和控制状态，每次点击一次。客户端基地行应与本次选择一致，前哨行继续显示 **红方前哨阵地 · 蓝方临时控制**。

   | 网页阵地 | 网页可选状态 | 客户端基地行的预期文字 |
   | --- | --- | --- |
   | 红方基地阵地 | 红方完全控制 | 红方基地阵地 · 红方完全控制 |
   | 红方基地阵地 | 蓝方临时控制 | 红方基地阵地 · 蓝方临时控制 |
   | 蓝方基地阵地 | 蓝方完全控制 | 蓝方基地阵地 · 蓝方完全控制 |
   | 蓝方基地阵地 | 红方临时控制 | 蓝方基地阵地 · 红方临时控制 |

3. 再选择“蓝方前哨阵地”和“红方完全控制”，触发一次。只应更新前哨行，最后一条基地通知仍在。停留 4 秒，两行都应继续显示。
4. 网页“局次与流程”切到另一局并点“应用局次”。两行应回到“未收到”。再次触发即可看到新局的通知。客户端点“停止”再点“启动数据源”，身份重新就绪后，两行应等待新通知。
5. 测完关闭客户端，运行 `.\simulator\scripts\stop.ps1`。外部已有的 Broker 由原启动者管理。

有 Release 构建时，可运行下方专项检查。它会自行启动临时 Broker、模拟器和真实 Qt 窗口，交错验证前哨与基地变化、非法报文、断线自重连及步兵只读。如果 Node 能加载 `playwright-core` 且已安装 Edge，加 `--browser` 会通过真实网页触发事件。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_outpost_event.py --configuration Release
```

## 手测全局特殊机制计时（T-024）

在仓库根目录打开两个 PowerShell。首次安装模拟器时运行 `.\simulator\scripts\start.ps1 -Install`。本机有 MQTT Broker 时脚本会复用，没有时先启动 Docker Desktop。若有自己启动的旧版模拟器，先运行 `.\simulator\scripts\stop.ps1 -KeepBroker`。

在第一个窗口启动模拟器。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

在第二个窗口构建并启动步兵只读客户端。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

1. 打开[模拟器网页](http://127.0.0.1:8000)，顶栏选择红方 3 号。客户端进入“工作台”，看到“订阅就绪”后向下找到“全局特殊机制”。新启动的模拟器尚未保存样本时，身份匹配后这里显示“未收到”。
2. 在网页“全局特殊机制计时”卡，机制编号填 `4,1,6,3,2,5`，对应秒数填 `-2,12,0,7,9,-1`，保持“机制计时周期发布（1 Hz）”勾选，点击“保存机制计时”。网页出现“已保存”，工作台约一个发布周期后依次显示下表六行。

| 编号 | 工作台实体 | 秒数 | 推进状态 |
| --- | --- | --- | --- |
| 4 | 蓝方前哨阵地 | −2 | 对方推进 |
| 1 | 己方堡垒被对方激活 | +12 | 仅显示计时 |
| 6 | 蓝方基地阵地 | 0 | 激活状态无变化 |
| 3 | 红方前哨阵地 | +7 | 己方推进 |
| 2 | 对方堡垒被己方激活 | +9 | 仅显示计时 |
| 5 | 红方基地阵地 | −1 | 对方推进 |

3. 删去网页秒数栏最后的 `,-1` 并保存。网页应提示两栏个数必须相同，工作台仍显示原六项。将两栏同时清空后保存，工作台应显示“当前无生效机制”。
4. 再保存编号 `3`、秒数 `7`。等工作台显示“红方前哨阵地 +7 秒 · 己方推进”后，取消勾选该项周期发布。网页保存成功时应保持未勾选并提示“已暂停”。等至少 4 秒，工作台应显示“已过期”并隐藏旧行。重新勾选后，网页应保持勾选并提示按 1 Hz 发布，工作台再次收到 +7 秒。
5. 在网页“局次与流程”把当前局次改为另一局并点“应用局次”。工作台应回到“未收到”，再次保存样本后恢复。结束时关闭客户端，运行 `.\simulator\scripts\stop.ps1` 停止自己启动的服务。

专项自动检查使用临时端口，包含红、蓝两个视角以及向客户端注入不等长报文。已有本轮 Release 构建时，在仓库根目录运行下方命令。要连同真实网页填表一起复验，需安装 Edge、Node.js，并使 Node 能解析 `playwright-core`。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_global_special_mechanism.py --configuration Release --browser
```

## 手测步兵复活状态（T-023）

在仓库根目录打开两个 PowerShell。第一次安装模拟器依赖时，先运行 `.\simulator\scripts\start.ps1 -Install`。如有本仓库的旧模拟器在运行，先执行 `.\simulator\scripts\stop.ps1 -KeepBroker`。若没有可用的本机 Broker，先启动 Docker Desktop。

第一个窗口启动模拟器。打开[模拟器网页](http://127.0.0.1:8000)，顶栏选红方 3 号步兵。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

第二个窗口启动客户端。该命令会先构建 Release。已有本轮构建时可加 `-SkipBuild`。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

在客户端“工作台”向下找到复活状态。等订阅就绪、静态身份匹配后，从网页执行下表。步兵全程只查看结果。

| 在模拟器网页操作 | 在 Qt 客户端观察 |
| --- | --- |
| 在红 3 静态状态卡把存活状态填 2，发送静态状态。新启动的模拟器先不填写复活表单。 | 静态状态显示战亡，复活数据仍等待首次报文。 |
| 在复活状态卡把待复活选“是”、总读条填 10、当前进度填 3、免费资格选“否”、所需金币填 42、付费资格选“是”，保存。 | 下一个发布周期可见进度 3 / 10、42 金币和两种不同的资格。读条显示原值。 |
| 把当前进度改成 10 并保存，静态状态仍填 2。随后将静态状态改为 1 并发送。 | 先看到 10 / 10，机器人仍战亡。只有静态状态报告存活后，客户端才显示存活。 |
| 再保存一份只提供当前进度 0、免费资格“否”的表单，其余字段选“未提供”或留空。 | 只显示明确提供的 0 和“否”。其余字段为横杠，旧的 42 金币已清除。 |
| 取消复活状态的周期发布，等至少 4 秒，再恢复发布。 | 复活数据过期，旧资格和价格隐藏。收到新报文后再次显示。 |
| 再次暂停该项，在客户端停止并重新启动数据源。 | 匹配身份后，复活卡等待本次连接的新数据。勾回发布开关后恢复。 |

结束时关闭客户端。若模拟器由你启动，用 `.\simulator\scripts\stop.ps1` 停止；需要保留 Broker 可加 `-KeepBroker`。自动复验可运行以下命令，结果在命令打印的 `logs/check-respawn-*` 目录。安装 Edge、Node.js 和可由 Node 解析的 `playwright-core` 后，可在命令末尾加 `--browser` 让检查实际操作网页。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_robot_respawn.py --configuration Release
```

## 手测一次存活受伤统计（T-022）

在仓库根目录打开两个 PowerShell。若旧版模拟器正在运行，先用 `.\simulator\scripts\stop.ps1 -KeepBroker` 停止旧后端并保留现有 Broker。首次使用时先运行 `.\simulator\scripts\start.ps1 -Install` 安装依赖，然后在第一个窗口运行下方启动命令。本机已有 MQTT Broker 时脚本会复用，没有时需先启动 Docker Desktop。

```powershell
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

第二个窗口启动步兵只读客户端。已有本轮 Release 构建时可加 `-SkipBuild`。

```powershell
.\scripts\run.ps1 -Configuration Release -ConfigFile configs/infantry.example.json
```

打开[模拟器网页](http://127.0.0.1:8000)，顶栏选红 3。客户端“工作台”应显示“订阅就绪”。向下滚动到“一次存活受伤统计”，初次匹配身份后应显示尚未收到。

| 在网页操作 | 在客户端观察 |
| --- | --- |
| 在“本次存活受伤统计”卡把累计受伤填 36、撞击填 1、击杀者 ID 填 0，其他格留空，点“保存受伤统计” | 约一个发布周期后出现 36、1 和“未检测到（0）”。其他分类显示横杠。 |
| 改成累计受伤 7，清空撞击和击杀者，再保存 | 累计为 7，撞击和击杀者都变为横杠。反复保存同一份数值仍为 7。 |
| 取消“统计周期发布（1 Hz）”，等待至少 4 秒，再勾回 | 统计显示过期，旧数字隐藏。重新收到报文后又显示 7。 |
| 在同一机器人的静态状态卡将“存活状态”填 2 并发送，等客户端静态状态显示战亡，再填 1 并发送 | 旧统计清空，等待本次生命的新统计。此时填 2 并保存，应只显示 2。更换当前局号也应清空。 |
| 网页顶栏切到蓝方 103，客户端保留红方 3 | 客户端提示等待本机器人身份。切回红 3 后由该机器人的新报文恢复。 |

手测结束关闭客户端，用 `.\simulator\scripts\stop.ps1` 停止自己启动的模拟服务。专项自动检查使用临时端口，不占用手测服务。在仓库根目录运行 `.\simulator\.venv\Scripts\python.exe tests/check_robot_injury.py --configuration Release`。安装 Edge、Node.js 和可由 Node 解析的 `playwright-core` 后，在命令末尾加 `--browser` 可连同真实网页填表一起复验。窗口观察、抓包和汇总写到本次输出的 `logs/check-injury-*` 目录。

## 手测步兵本机接收自检（T-080）

在客户端的 **运行信息 → 步兵本机接收自检** 查看 MQTT、匹配身份、模块、UDP、组帧和解码的当前状态及原因。它只检查本机能观察到的接收情况。控制器、官方授权、实际硬件安装、真实图源和现场条件保持“未验证”；模拟器全在线也不能证明比赛合格。

所有命令在仓库根目录的 PowerShell 执行。先关闭要构建版本的旧客户端，再构建 Release；本轮交付的电脑已有构建时可跳过构建。

```powershell
.\scripts\build.ps1 -Configuration Release
.\simulator\scripts\check.ps1 -Runtime
```

若模拟器未运行，先打开 Docker Desktop，再执行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。首次未安装依赖时执行 `.\simulator\scripts\start.ps1 -Install -CurrentRobotId 3`。若检查已通过，可复用已有模拟器；T-080 没有修改其协议或后端。打开[模拟器网页](http://127.0.0.1:8000)，顶栏选择 **红3 步兵**，先停止推流。另一个 PowerShell 启动客户端：

```powershell
.\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile configs/infantry.example.json -LogDirectory logs/manual-selfcheck
```

工作台应显示“订阅就绪”，再切到运行信息。清单超出窗口时向下滚动，模块逐项和现场未验证项均可查看。手测过程中可在工作台和运行信息间切换；停止和启动数据源按钮在工作台。

| 操作 | 自检清单及工作台应看到什么 |
| --- | --- |
| 先不推流，模块全部保持“未提供” | MQTT 与匹配身份可就绪；适用模块为未收到；UDP 已绑定仍不能声称已收到视频，组帧和解码等待新数据。红3的42mm测速与安装权限为不适用，不计为模块故障。 |
| 网页 `RobotModuleStatus` 中把电源管理设0、RFID设2、装甲保持未提供，其余适用项设1，保存 | 各行分别给出离线、安装不规范、未收到和在线原因；模块汇总不能显示就绪。装甲只显示一个协议状态。 |
| 将红3的九个适用模块都设1，保存 | 模块汇总及这九项就绪。42mm两项仍不适用；硬件安装仍未验证。 |
| 取消“模块周期发布（1 Hz）”，等待至少4秒；网页把血量改321并发送动态状态 | 模块及适用项过期；MQTT、身份仍可就绪，工作台血量更新。重新勾选模块周期发布后，由新模块报文恢复就绪。 |
| 网页顶栏临时改蓝103，客户端仍接收红3 | 匹配身份异常，不能继续沿用红3的旧模块就绪结论。网页改回红3后等待新报文恢复。 |
| 网页选择已有视频，切换后开始推流 | 工作台出现实际画面；自检中的UDP、组帧和解码分别就绪。完整帧数增长不代表解码必然成功，要分别看各行。 |
| 网页停止推流，等待至少3秒；再次修改血量 | 视频各层变为过期，工作台末帧标为过期；MQTT、身份和模块继续按各自输入变化，血量仍更新。累计视频计数不会使自检继续显示就绪。 |
| 网页重新推流 | 同一客户端恢复新画面，视频相关项重新就绪。停止后可换一段易区分的影片复测。 |
| 网页先停流并暂停模块发布，客户端工作台停止，再启动数据源 | 停止时旧就绪结论和画面清除；重开后模块及视频等待本次新数据。恢复模块发布和推流后再恢复就绪。 |

如需看“已有完整帧，但尚不能解码”的区分，网页保持停止推流，另开 PowerShell 运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --wait-for-keyframe`。工具先发红片并停下，按提示回车后发缺少起始参数的普通蓝帧；此时UDP与组帧可就绪，解码仍应提示等待可解码画面或异常，旧红帧不能当作实时。再次回车发完整蓝片后，应恢复蓝色新画面。不要同时开网页推流和这个工具。

结束时关闭本轮客户端，网页停止推流。若模拟器是本轮自己启动的，执行 `.\simulator\scripts\stop.ps1 -KeepBroker`；复用原有服务时可保留运行。自动复测会使用临时端口并清理自己的窗口和服务，不需要关闭默认8000/3333服务：

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_receive_selfcheck.py --configuration Release
```

该检查覆盖独立模块字节、真实模拟器发布、Qt显示、视频分层、停止重开及零业务发布，结果见命令打印的 `logs/check-receive-selfcheck-*/summary.json`。官方设备和机器人实机仍另行验证。

## 手测机器人模块状态（T-021）

本节只测 `RobotModuleStatus`，**不需要视频文件、控制器或机器人实机**。全部命令在仓库根目录的 PowerShell 执行。客户端显示 10 项模块状态和单独的 42mm 安装权限；协议只提供一个装甲状态，不能据此判断四块装甲各自是否正常。以下都是本地模拟接收测试，不能作为官方设备或席位授权的验证。

### 启动本轮版本

1. 关闭旧 Qt 客户端，先构建要手测的版本：

   ```powershell
   .\scripts\build.ps1 -Configuration Release
   ```

2. 本机原有 8000 服务若是在修改前启动的，仍运行旧代码；仅刷新网页不能更新后端。打开 Docker Desktop 后，先停止本仓库旧模拟器并保留 Broker，再启动新模拟器。首次缺少 Python 环境时，先单独执行 `.\simulator\scripts\start.ps1 -Install`。

   ```powershell
   .\simulator\scripts\stop.ps1 -KeepBroker
   .\simulator\scripts\start.ps1 -CurrentRobotId 3
   .\simulator\scripts\check.ps1 -Runtime
   ```

   应看到 `Simulator ready`、`MQTT ready`，检查中的 MQTT 握手和网页健康检查通过。启动脚本会复用已有 Broker，不替换其所有权。若端口被其他进程占用，先确认占用者，不要关闭无关程序。

3. 打开[模拟器网页](http://127.0.0.1:8000)，用 Ctrl+F5 刷新，顶栏 **OPERATOR** 选 **红3 步兵**。在“2027 当前机器人基础状态”中找到 `RobotModuleStatus` 卡，应有“保存模块状态”和“模块周期发布（1 Hz）”开关；若仍显示“旧版工具”，说明页面或服务尚未更新。先保持视频停止推流。
4. 在另一 PowerShell 启动客户端：

   ```powershell
   .\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile configs/infantry.example.json -LogDirectory logs/manual-module-status
   ```

   工作台应显示“订阅就绪”。向下滚动查看“机器人模块”。初始未提供的适用项显示“未收到”，不自动显示在线；42mm 测速与安装权限在红3显示“不适用”。

### 红3状态、过期与恢复

| 操作 | 客户端与网页应看到什么 |
| --- | --- |
| 网页把电源管理选为 `0 离线`、RFID 选 `1 在线`、灯条选 `2 安装不规范`，其余保持“未提供”，点“保存模块状态” | 网页出现“已保存；按 1 Hz 周期发布”。下一周期客户端对应三项显示离线、在线、安装不规范且视为离线；其余适用项仍为未收到。 |
| 依次把同一适用模块切换为 0、1、2，每次保存并等待下一周期 | 客户端严格跟随所选值，不将 2 显示为在线。装甲只有一行整体状态，不出现四块假定值。 |
| 把已填写的一项重新选为“未提供”，保存 | 下一周期该项变为“未收到”，先前值不会残留；其他已填写项保留。 |
| 取消“模块周期发布（1 Hz）”，等待至少 3 秒（界面刷新可再等 1 秒） | 网页反馈模块发布已暂停；客户端模块消息及适用项显示数据过期，不继续声称当前在线。 |
| 保持模块发布暂停，在 `RobotDynamicStatus` 把当前血量改为 321，点“发送动态状态” | 同一个客户端的当前血量更新为 321，模块仍过期。证明只停了模块消息，MQTT 接收仍工作。 |
| 重新勾选模块周期发布 | 下一周期模块新数据恢复，过期提示消失；此前显式设置的 0、1、2、未提供保持各自含义。 |
| 再暂停模块发布，在客户端点“停止”，然后“启动数据源” | 停止时旧模块状态清空；重开等待本次会话的新模块消息，不沿用旧在线结论。重新勾选网页模块发布后应恢复。 |

模块发布开关是模拟器的单消息故障注入工具，不是官方协议字段。网页保存只改变模拟数据，由 1 Hz 周期统一发送；连续点击不应额外增加立即发布。后端收到非法值会拒绝整次修改并保留旧状态，自动检查覆盖权限值 2、模块值 3、数组装甲及旧激光字段等错误输入。

### 红1安装权限及空中角色

为了查看其他机器人字段，关闭刚才的客户端，在同一个 PowerShell 中创建**唯一临时接收配置**，不覆盖示例或已有个人配置：

```powershell
$moduleProfile = Join-Path ([IO.Path]::GetTempPath()) ('rm27-module-' + [guid]::NewGuid().ToString('N') + '.json')
$moduleConfig = @{ mode = 'simulation'; seat = 'infantry'; mqtt = @{ robotId = 1 }; video = @{ bindAddress = '127.0.0.1'; port = 3334 } }
[IO.File]::WriteAllText($moduleProfile, ($moduleConfig | ConvertTo-Json -Depth 4), [Text.UTF8Encoding]::new($false))
.\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile $moduleProfile -LogDirectory logs/manual-module-heavy
```

1. 网页 **OPERATOR** 改为 **红1 重装**，保持模块周期发布开启。客户端收到匹配的红1静态身份后，42mm 测速和安装权限变为适用，17mm 测速显示不适用。若网页仍是红3，客户端会等待匹配身份，不应把红3模块套给红1。
2. 在网页将 **42mm 模块安装权限** 先选 `0 无权限` 保存，再选 `1 有权限` 保存，客户端应分别显示“未拥有安装权限（0）”与“拥有安装权限（1）”。权限框没有 2；它不是激光开关，也不表示已经安装成功。可将 42mm 测速保持“未提供”或选 0，确认它与安装权限分别显示。
3. 此配置的 `seat` 仍是 `infantry`，只用于本地只读观察红1机器人数据；没有开启重装操控，也不能证明官方授予重装权限。查看完关闭该客户端，在同一个 PowerShell 将**刚创建的临时文件**切为红6后启动：

   ```powershell
   $moduleConfig.mqtt.robotId = 6
   [IO.File]::WriteAllText($moduleProfile, ($moduleConfig | ConvertTo-Json -Depth 4), [Text.UTF8Encoding]::new($false))
   .\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile $moduleProfile -LogDirectory logs/manual-module-aerial
   ```

4. 网页选择 **红6 空中**。匹配身份到达后，电源管理、图传、主控适用；RFID、灯条、两种测速、定位、装甲、电容及42mm安装权限显示不适用，不应计作离线故障。网页对应非适用选择框禁用。红1与红6模块值各自保存，不能因换机器人串值。
5. 结束时关闭本轮客户端，在该 PowerShell 执行 `Remove-Item -LiteralPath $moduleProfile` 清除本节创建的临时配置；网页停止推流，再运行 `.\simulator\scripts\stop.ps1 -KeepBroker` 关闭本轮模拟器并保留复用的 Broker。若本轮也专门启动了 Broker 且无需保留，可改用不带 `-KeepBroker` 的停止命令；脚本仍只处理记录为自身所有的资源。

### 自动复测入口

首次准备测试依赖时执行 `.\simulator\.venv\Scripts\python.exe -m pip install -e "./simulator[test]"`，然后运行：

```powershell
.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_module_status
.\simulator\.venv\Scripts\python.exe tests/check_robot_module_status.py --configuration Release
```

第一条检查独立固定字节、各字段范围和存在性、按身份分开的模拟状态、网页事件处理及 1 Hz 发布与停止。第二条需要可交互的 Windows 桌面和已构建的 Release，使用独立临时端口启动真实 Qt 客户端、Broker 与模拟器；运行结束会关闭这些测试资源，并打印本次报告目录。实际是否通过以当次输出及 `summary.json` 为准。Debug 复测先构建 Debug，再把第二条参数改为 `--configuration Debug`。官方设备与机器人实机另行验证。

## 图传及既有功能手测准备

以下命令在 **RM27_Client 仓库根目录**的 PowerShell 中执行。客户端使用步兵模拟配置和红方 3 号。先运行 `.\scripts\build.ps1 -Configuration Debug` 构建本次手测的版本。Qt 6.8 或以上的套件需含 Qt Multimedia。客户端和模拟器都使用 PATH 中的 FFmpeg。首次使用模拟器时，运行 `.\simulator\scripts\start.ps1 -Install` 准备 Python 环境。

准备两段画面容易区分的本地视频，放入 `simulator/resources/videos/`。本机已有 `testdemo.mp4`（动态图案）和 `demo-1080p60-hevc.mp4`（录屏）时可直接使用。新机器可用下面两条命令分别生成 640×360 的动态图案与 1920×1080 的静态彩条，只生成缺少的文件。

```powershell
.\simulator\.venv\Scripts\python.exe -m simulator.tools.create_test_video
ffmpeg -n -f lavfi -i smptebars=size=1920x1080:rate=60 -t 2 -c:v libx264 -pix_fmt yuv420p simulator/resources/videos/bars-1080p60.mp4
```

## 打开模拟器和客户端

1. 在第一个 PowerShell 中运行 `.\simulator\scripts\check.ps1 -Runtime`。若 `MQTT handshake` 与 `Simulator HTTP health` 都显示 `passed`，直接打开[模拟器网页](http://127.0.0.1:8000)。从服务关闭状态启动时，先打开 Docker Desktop，再运行以下命令，等到出现 `Simulator ready` 和 `MQTT ready`。

   ```powershell
   .\simulator\scripts\start.ps1 -CurrentRobotId 3
   ```

2. 若旧客户端仍打开，在旧窗口的“工作台”点“停止”，释放本机 UDP/3334 后可以保留旧窗口。另开一个 PowerShell 运行本次构建的客户端，保持新窗口开启。

   ```powershell
   .\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json
   ```

3. 网页顶栏的 **OPERATOR** 选 **红3 步兵**，客户端“工作台”应显示“订阅就绪”。进入“运行信息”确认“图传 UDP 收包”已绑定 `127.0.0.1:3334`。若绑定失败，检查是否已有另一个客户端占用该端口。

## 手动观察结果

| 测什么 | 操作 | 应看到什么 |
| --- | --- | --- |
| 网页数值是否到达客户端 | 在网页“2027 当前机器人基础状态”的 `RobotDynamicStatus` 卡把“当前血量”改为 321，点“发送动态状态”。也可以再改为 322 重测。 | 客户端“工作台 → 当前机器人血量”跟随变化。若仍显示横杠，重新核对网页顶栏红 3 与“订阅就绪”。 |
| 工作台能否显示录屏 | 先在工作台观察等待画面的提示。在网页“图传控制 → 选择视频”选 `testdemo.mp4`，点“切换”，核对“当前视频”后点“开始推流”。只用网页这一个发送入口。调节客户端窗口大小，切到“运行信息”再返回工作台。 | 工作台出现动态图案并保持原比例。“运行信息”的已解码帧数增长，动态图案对应尺寸为 640×360。返回工作台可以继续看到新画面。 |
| 停流和重新推流 | 网页点“停止推流”，客户端保持开启。等几秒，确认过期提示后，改选另一段录屏或 `bars-1080p60.mp4`，点“切换”，再点“开始推流”。 | 停流后保留末帧并标明画面已过期。重新推流后显示第二段录屏或彩条，过期提示消失。用上述 1080p 文件时，“运行信息”显示 1920×1080。 |
| 停止并重开会话 | 网页先停流。在客户端“工作台”点“停止”，观察画面后再点“启动数据源”。保持几秒，最后让网页重新推流。 | 停止会话时画面清空。重开后工作台等待首帧，“运行信息”解码计数为 0、旧尺寸清空。新的输入到达后画面恢复。 |
| 离线解码能否读到末帧 | 在第一个 PowerShell 中对本机准备好的 `.hevc` 文件运行下方两条解码命令。可以让客户端保持打开。 | 第一条逐帧列出 3 个 1920×1080 结果及像素摘要，末行 `stopped`；整段录屏末行 `completed`，`frames` 为 3762。这是 62.7 秒离线录屏的确定帧数。 |
| 同一文件在损坏后能否恢复 | 按[离线恢复手测](../../libs/video/README.md#手动核对同一文件损坏后恢复)生成并打开两段相连的短片。 | 工具报告前段的解码错误，第二段从关键帧起连续 12 帧与原始像素一致。回归会打印实际恢复序号。 |
| 后台解码交付的帧能否保留 | 运行 [后台像素帧手测](../../libs/video/README.md#手动核对后台交付的像素帧)。同一个工具先在第 3 帧停止，再打开另一尺寸的单帧文件。 | 第二段从序号 1 开始，结束后还能读出第一段的 1920×1080 首帧，像素摘要与原值相同。这一步可在工作台保持打开时单独运行。 |

```powershell
$clip = 'simulator/resources/videos/demo-1080p60.hevc'
.\scripts\run.ps1 -Configuration Debug -SkipBuild -HevcFile $clip -StopAfter 3
.\scripts\run.ps1 -Configuration Debug -SkipBuild -HevcFile $clip | Select-Object -Last 1
```

录屏放在本机 `simulator/resources/videos/`。其他机器可用自己的本地视频测试推流，用 [HEVC 解码回归](../../tests/check_hevc_decode.py) 生成已知像素短片。

要自动复现，在可交互的 Windows 桌面运行下面的检查。第一条对比解码像素与先后顺序，第二条从正常启动的 Qt 工作台截取实际像素，核对两种画面、过期、恢复和清空。检查使用临时端口和独立窗口，窗口手测可以单独进行。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_decode.py --configuration Debug
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_display.py --configuration Debug
```

### 手测最近有效 UDP 包距今多久

1. 按上方“打开模拟器和客户端”进入红 3 步兵模拟会话。让网页先停止推流，在客户端“工作台”点“停止”再点“启动数据源”。打开“运行信息”，确认 UDP 已绑定。应看到“最近 1 秒有效 UDP 收包：0 包/秒”，下方显示等待本会话首个有效包。
2. 网页“图传控制”选 `testdemo.mp4`，点“切换”后点“开始推流”。有效包总数应增加，每秒收包数应大于 0，距最近有效包的时间应接近 0 秒。每个通过包头和长度校验的分片算一个包，一帧画面可包含多个分片。
3. 网页点“停止推流”，保持客户端运行。最后一包离开一秒窗口后，下一次界面刷新应显示 0 包/秒。有效包总数应停住，距今秒数继续增加。在网页红 3 的 `RobotDynamicStatus` 卡把当前血量改成一个新值（如 322），点“发送动态状态”。回到同一客户端的“工作台”，应看到新血量和已过期的画面。
4. 网页再次开始推流，每秒收包数应重新大于 0。网页停流后在客户端停止数据源，“运行信息”的速率应显示横杠。再启动数据源，首包到达前应显示 0 包/秒。结束时关闭自己打开的客户端，自己启动的模拟器可用 `.\simulator\scripts\stop.ps1` 关闭。

### 手测完整组帧速率

1. 从上方“打开模拟器和客户端”启动红 3 步兵会话。网页停止推流，客户端“工作台”点“停止”，再点“启动数据源”。进入“运行信息”，确认 UDP 已绑定，两项读数为 0 包/秒和 0 帧/秒。
2. 保持“运行信息”打开，在仓库根目录另开一个 PowerShell 运行下方命令。工具先发五秒红片，两个读数都应大于零。每个有效分片计一个包，一帧的所有分片收齐后才计一个完整帧。

   ```powershell
   .\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --consecutive-loss
   ```

3. 工具提示开始发送 16 组缺片样本后，继续看两项读数。最后一帧红片离开一秒窗口后，应能看到**还有包/秒，完整组帧为 0 帧/秒**。工具暂停等待回车时，等最后的包也退出窗口，两项都应归零，累计完整帧仍是 300。
4. 在工具窗口按回车。五秒蓝片发送期间两项读数都应回升。发完一秒并刷新后，两项归零，累计完整帧为 600。客户端停止数据源时两项显示横杠，再启动后均从零开始。最后按[结束测试](#结束测试)关停自己打开的资源。

### 手测解码输出速率

1. 按[打开模拟器和客户端](#打开模拟器和客户端)启动红 3 步兵模拟会话，使用本次构建的客户端。网页先点“停止推流”，保留模拟器和 MQTT。在客户端“工作台”点“停止”再点“启动数据源”，等到“订阅就绪”。进入“运行信息”，确认 UDP 已绑定 `127.0.0.1:3334`，最近一秒的有效包、完整组帧、解码输出均为零。
2. 保持“运行信息”打开，另开 PowerShell，在仓库根目录运行下面的命令。工具会自行生成红、蓝测试片，无需准备视频文件；此时只使用这个工具发送视频。

   ```powershell
   .\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --wait-for-keyframe
   ```

3. 五秒红片期间，完整组帧和解码输出读数应大于零。工具暂停后，有效包和完整组帧速率先归零，解码器排出尾帧时解码速率可能短暂仍大于零；最后一次像素输出满一秒后，解码速率也应归零，累计解码为 300 帧。回到工作台可看到过期红色末帧。在网页把红 3 血量改为 322 并点“发送动态状态”，确认同一工作台仍收到新血量。
4. 切回“运行信息”，在发送工具中按第一次回车。接下来约五秒应看到**完整组帧/秒大于零、解码输出为 0 帧/秒**。原因是完整压缩帧已收到，却缺少参数集和起始关键帧。工具再次暂停并排空后，累计完整帧为 595、已解码为 300；工作台保留过期红色画面，解码栏会给出等待或失败原因。
5. 保持“运行信息”打开，在工具中按第二次回车。完整蓝片到来后，组帧和解码输出读数都应回升；回到工作台应看到蓝色和“正在播放”。发送结束后等待尾帧排空，再看运行信息：累计完整帧为 895、已解码为 600，三项速率最终均归零。瞬时速率使用本机滚动一秒窗口，会随输出节奏变化，不要求每次读数恰好为 60。
6. 在工作台点“停止”，运行信息中的解码输出应显示横杠。保持发送工具已退出，再点“启动数据源”，解码输出应从零开始，旧帧不能增加新会话计数。结束时按[结束测试](#结束测试)关闭本轮启动的资源。中途退出发送工具可按 Ctrl+C。

解码输出统计每个后台像素帧，界面只保留最新待显示帧时仍会计入全部解码输出，因此该读数不等同于屏幕刷新率。普通帧已收到但不能解码的累计数及画面也可按[缺少解码起点的对照表](#手测缺少解码起点时的画面)核对。

自动复测先准备模拟器测试依赖：`.\simulator\.venv\Scripts\python.exe -m pip install -e "./simulator[test]"`。在可交互的 Windows 桌面运行下列命令；检查会自行使用临时端口启动并关闭测试客户端、Broker 和模拟器。第一条还会单独发一帧，核对输入速率已零时排出的尾帧计为 1 帧/秒，随后解码速率归零，报告写入 `logs/check-simulated-loss-*/summary.json`，截图为 `decode-rate.png`。第二条检查绑定失败、停止和重开等边界。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug
.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Debug
```

两条命令使用已构建的版本；复测 Release 时先运行 `.\scripts\build.ps1 -Configuration Release`，再把配置参数改为 `--configuration Release`。

### 手测控件交付速率

本轮在“运行信息”增加“最近 1 秒控件交付”，与解码输出并列。它只计客户端实际交给视频控件的新帧；多帧合并后仅交付最新一帧时，解码数与交付数可以不同。两项都使用本机滚动一秒窗口，均不代表物理屏幕刷新率。

1. 在仓库根目录的 PowerShell 运行 `.\scripts\build.ps1 -Configuration Debug`，再运行 `.\simulator\scripts\check.ps1 -Runtime`。若服务未启动，打开 Docker Desktop，运行 `.\simulator\scripts\start.ps1 -CurrentRobotId 3`。打开[模拟器网页](http://127.0.0.1:8000)，选择 **红3 步兵**，先点“停止推流”。
2. 另开 PowerShell，运行 `.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json`。等到“订阅就绪”，打开“运行信息”，确认 UDP 绑定成功，解码输出和控件交付均为 **0 帧/秒**。若 UDP 绑定失败，两项显示横杠，应先关闭占用该端口的旧客户端，再停止并重开数据源。
3. 另开一个 PowerShell，在仓库根目录运行下方命令。工具自行生成红、蓝短片，保留模拟器和 MQTT，此时只由该工具发送视频。

   ```powershell
   .\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --wait-for-keyframe
   ```

4. 五秒红片期间，两项速率均应大于零；回到工作台可看到红色画面。工具暂停后等待尾帧排空，两项均归零。反复切换“工作台”和“运行信息”三次，两项应保持零；旧画面应标为过期。此时在网页将红 3 血量改为 322 并点“发送动态状态”，工作台仍应收到新血量。
5. 在发送工具中按第一次回车。约五秒内完整组帧/秒应大于零，解码输出与控件交付均为零，因为收到的普通蓝帧缺少解码起点。工具再次暂停时，工作台仍保留过期红色，解码栏给出等待或错误提示。
6. 按第二次回车，完整蓝片到来后两项速率回升，工作台变蓝。保持“运行信息”打开时，后台仍向保留的控件交付新帧，因此控件交付可以持续增长。发送结束并排空后，两项再次归零；不要求各次瞬时读数相等或恰好为 60。
7. 保持发送工具已经退出，在工作台点“停止”，两项显示横杠；再点“启动数据源”，首个新画面前两项从零开始，旧帧不计入新会话。结束时按[结束测试](#结束测试)关闭本轮打开的窗口和服务。

自动复测使用上节两条命令。录屏检查还会单独发送一帧：有效包与完整组帧速率归零后，尾帧解码输出和控件交付均为 **1 帧/秒**，随后归零；静默期间三次切页，每次持续采样至少 300 ms，每个读数都须为零。报告在 `logs/check-simulated-loss-*/summary.json`，逐项读数在 `window.jsonl`，四项速率截图沿用 `decode-rate.png`。固定字节检查另外覆盖绑定失败、无效内容、停止和重开。多个解码输出合并为一个控件帧的精确计数由 C++ `simulation_frame_delivery` 检查覆盖。

### 按已知包数验证收包速率

在本机可交互的 Windows 桌面打开 PowerShell，在仓库根目录运行下面的检查。它在独立端口启动 Qt 窗口。乱序的三个分片、一个重复片和两个短包应得到 4 包/秒、1 完整帧/秒、丢弃 2 包。静默后两项速率归零。接着送入单片完整帧，应为 1 包/秒、1 帧/秒。再等一秒后只送缺片帧的一片，应为 1 包/秒、0 帧/秒。终端会打印包含报告、窗口读数和诊断页截图的目录。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_udp_receive.py --configuration Debug
```

### 手测本机录屏丢一片并恢复

1. 按[打开模拟器和客户端](#打开模拟器和客户端)启动两者，选择红 3。网页点“停止推流”，保持模拟器和 MQTT 运行。要从零计数，可在客户端“工作台”点“停止”，再点“启动数据源”。确认“订阅就绪”，且“运行信息”显示 UDP 已绑定 `127.0.0.1:3334`，再回到工作台。
2. 在仓库根目录另开 PowerShell，运行下方命令。工具会生成测试片并发送五秒红色画面，然后故意漏发下一帧的一个分片，暂停在回车提示。保持该终端开着。

   ```powershell
   .\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo
   ```

3. 红色画面先显示“正在播放”，停发约一秒后应保留红色并标明“画面已过期”。打开“运行信息”，从零开始的会话应显示完整帧 300、丢帧 1（超时 1）、在途 0 帧、缓存 0 字节。尾帧排空后应显示已解码 300 帧、排队 0 帧。等待期间在网页“当前血量”填 321 并点“发送动态状态”，回到工作台确认血量更新，画面仍为过期的红色。
4. 保持客户端会话开启，在发送工具的 PowerShell 窗口按回车。工作台应出现五秒蓝色画面并恢复“正在播放”。发送结束后蓝色末帧也会过期。此时完整帧和已解码帧均应到 600，超时仍为 1，在途、缓存和解码排队均回到 0。测试工具会自行退出，最后按下方结束步骤关闭自己启动的服务。

同一回环丢片场景的自动检查会自行打开测试窗口、分配临时端口并截图。首次运行自动检查时，用 `.\simulator\.venv\Scripts\python.exe -m pip install -e "./simulator[test]"` 安装测试依赖。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug
```

### 手测缺少解码起点时的画面

1. 按[打开模拟器和客户端](#打开模拟器和客户端)启动红 3 步兵会话。网页点“停止推流”，保留 MQTT。在工作台点“停止”再点“启动数据源”，等到“订阅就绪”，确认运行信息中 UDP 已绑定 `127.0.0.1:3334`。测试工具会生成红、蓝短片。
2. 另开 PowerShell，从仓库根目录运行以下命令。看到五秒红片后，工具会故意漏掉一片并暂停。等红色末帧标为“画面已过期”。在网页修改当前血量并点“发送动态状态”，工作台应收到新值。

   ```powershell
   .\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --wait-for-keyframe
   ```

3. 在发送工具里按第一次回车。它会用约五秒发送 295 个缺少解码起点的普通蓝帧，再次暂停。工作台仍应显示过期的红色和等待可解码画面的提示。打开“运行信息”，此时可以区分收到的完整帧和真正解出了画面的帧。暂停后等待尾部排空，可以看到本段的解码错误。
4. 回到工作台，在发送工具里按第二次回车。同一窗口应出现蓝色并显示“正在播放”。五秒后发送结束，末帧自然过期。核对下表后点“停止”，画面应清空。关停服务见[结束测试](#结束测试)。

| 观察时机（从零计数，等每段排空） | 完整帧 | 已解码帧 | 工作台 |
| --- | ---: | ---: | --- |
| 第一次回车前 | 300 | 300 | 红色末帧过期 |
| 普通帧发完、第二次回车前 | 595 | 300 | 红色仍过期 |
| 完整蓝片发完 | 895 | 600 | 蓝色末帧过期 |

三次暂停或结束后，超时应累计 1 次，在途分片和解码排队均应归零。上节的 Qt 自动检查也会验证普通帧直接接上完整蓝片时的恢复。

### 手测本机录屏连续多帧缺片

1. 按[打开模拟器和客户端](#打开模拟器和客户端)启动红 3 步兵模拟会话。网页点“停止推流”，保持 MQTT 运行。在客户端点“停止”，再点“启动数据源”，令计数从零开始。等“订阅就绪”，确认 UDP 已绑定 `127.0.0.1:3334`。
2. 在仓库根目录另开 PowerShell，运行下方命令。工作台会先显示五秒红片（300 帧）。将网页和工作台并排，便于在接下来约八秒的缺片期间看到变化。

   ```powershell
   .\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --consecutive-loss
   ```

3. 工具提示“开始发送 16 组缺片样本”时，在网页将红 3 的“当前血量”改为一个新值，点“发送动态状态”。工作台应更新血量，红色末帧在约一秒后标为“画面已过期”。可以截一张同时包含新血量和过期红帧的图。若错过这八秒，可在回车提示处补查静默期间的血量更新，或从第 1 步重跑观察缺片发送期间的更新。
4. 每组 12 帧各漏一个分片，组间停 0.5 秒。本机组帧上限为 8 个在途帧，预计每组 4 帧超出预算，其余 8 帧超时。看到回车提示后，在“运行信息”核对下表第一行。页面显示采样瞬间的在途帧数，切页时可能已经归零。
5. 回到工作台，在发送工具中按一次回车。同一窗口应恢复“正在播放”，显示五秒蓝片（300 帧）。可在播放期间再截一张，结束后等尾帧排空再核对第二行。最后在客户端点“停止”检查画面清空，按[结束测试](#结束测试)关闭自己启动的服务。

| 从零开始的会话，排空后预期 | 完整帧 / 已解码帧 | 组帧丢帧（超时 / 超出预算） | 在途帧 / 缓存字节 / 解码排队 | 工作台 |
| --- | ---: | ---: | ---: | --- |
| 16 组缺片发完，按回车前 | 300 / 300 | 192（128 / 64） | 0 / 0 / 0 | 红色末帧过期，保留更新后的血量 |
| 蓝片发完 | 600 / 600 | 192（128 / 64） | 0 / 0 / 0 | 保留蓝色末帧，静默后标记过期 |

自动复测可运行 `.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug --consecutive-loss`。终端会打印本次证据目录，内含缓存峰值、窗口状态、过期红帧和恢复蓝帧截图。若只想核对发出的包，运行 `.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams --loss-series-report logs/loss-series-manifest.json` 可保存独立抓取的逐帧清单。

### 手测本机录屏首帧分片倒序

1. 按[打开模拟器和客户端](#打开模拟器和客户端)启动红 3 步兵模拟会话。网页点“停止推流”，保留 MQTT。客户端工作台点“停止”再点“启动数据源”，让计数从零开始。等到“订阅就绪”，在“运行信息”确认 UDP 已绑定 `127.0.0.1:3334`，回到工作台。
2. 另开 PowerShell，在仓库根目录运行以下命令。工具会自行生成测试片，先发五秒红片，随后停发并等你按回车。

   ```powershell
   .\simulator\.venv\Scripts\python.exe -m simulator.tools.video_loss_demo --reverse-first-frame
   ```

3. 确认红色末帧标为“画面已过期”。在“运行信息”查看完整帧和已解码帧，等尾帧排空后应各为 300，最近完整帧号为 299，组帧丢帧为 0。此时可在网页修改红 3 血量并点“发送动态状态”，工作台仍应收到新值。
4. 回到工作台，在发送工具中按一次回车。工具会将蓝片首帧（帧号 300）的全部分片倒序发出，其余 299 帧按正常顺序发送。同一窗口应显示蓝色和“正在播放”。五秒蓝片结束后等末帧过期，在“运行信息”核对最近完整帧号 599、完整帧与已解码帧各 600、丢帧 0，在途、缓存和解码排队均为 0。
5. 在客户端点“停止”，应清空画面。按[结束测试](#结束测试)关停本轮启动的资源。独立抓包和自动窗口复测可分别用下方命令执行，均使用临时端口。

```powershell
.\simulator\.venv\Scripts\python.exe -m simulator.tools.check_video_datagrams --reverse-first-report logs/video-reverse-first-wire/manifest.json
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_loss.py --configuration Debug --reverse-first-frame
```

### 复测 1080p60 录屏的超时与卡顿

如果模拟器后端在更新代码前已启动，先在网页停止推流，运行 `.\simulator\scripts\stop.ps1`，再按上方步骤启动模拟器和新版步兵客户端。客户端进入“订阅就绪”后，在网页选 `demo-1080p60-hevc.mp4`、点“切换”，再开始推流。

让 62.7 秒的录屏循环播放至少 65 秒，观察画面进入第二圈时是否连贯。在“运行信息”确认系统 UDP 接收缓冲的实际字节数，本机目标为 2,097,152。新会话中组帧超时应保持 0。网页停止推流后等尾帧排空，完整帧数和解码帧数应一致，解码栏应无缺参考帧错误。工作台应保留最后画面并标明过期。

下面的自动检查使用临时端口和独立窗口，统计发送端和 Qt 显示控件两处超过 100 毫秒的间隔，并核对大帧收包。录屏放在本机 `simulator/resources/videos/`；其他机器可以用 `--recording` 指定含大帧的 1080p60 MP4。

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_simulated_video_pacing.py --configuration Debug
```

### 手测单次链路诊断快照

本轮增加“运行信息 → 保存诊断快照”。在仓库根目录先检查服务，已启动时直接复用；未启动时打开 Docker Desktop，再执行启动命令：

```powershell
.\simulator\scripts\check.ps1 -Runtime
# 仅在模拟器未运行时执行：
.\simulator\scripts\start.ps1 -CurrentRobotId 3
```

浏览器打开 `http://127.0.0.1:8000`，选择红 3，先停止推流。另开 PowerShell 启动客户端；本机已构建 Debug，可直接使用 `-SkipBuild`，其他机器先运行构建脚本：

```powershell
.\scripts\run.ps1 -Configuration Debug -SkipBuild -ConfigFile configs/infantry.example.json -LogDirectory logs/manual-snapshot
```

每次保存后等待“已保存诊断快照”，文件为 `logs/manual-snapshot/link-snapshot.json`。同一路径只保留最后一次成功保存的状态；如需比较，先自行复制上一份。点击保存期间按钮暂不可用，完成后可继续操作。

| 场景 | 手动操作 | 应看到的结果 |
| --- | --- | --- |
| 无视频输入 | 确认“订阅就绪”，进入运行信息保存 | `udp.state` 为 `bound`，四项 `*_last_second` 为字符串 `"0"`，包龄/包头为 `null`，解码为 `waiting`。MQTT 订阅就绪与各消息实际收到分别记录。 |
| 播放 | 网页选 `testdemo.mp4` 或本机录屏，切换后开始推流；确认客户端有画面，再保存 | 有效包、完整帧、解码输出和控件交付有计数；`decode.state` 为 `playing`，有像素尺寸。瞬时值可能不同，不要求恰好为 60。 |
| 视频静默、MQTT仍活跃 | 网页停止推流，等待至少 3 秒；改红 3 血量并确认客户端更新，再保存 | 四项速率归零，累计数保留，包龄增加，`decode.state` 为 `stale`、`frame_stale` 为 `true`；MQTT 仍为 `connected`，动态状态 `received=true`、`stale=false`。 |
| 停止与重开 | 工作台停止，保存；随后启动数据源、保持网页停流，再保存 | 停止时 MQTT 为 `disconnected`、十类消息 `received=false`；UDP/解码为 `stopped`，速率为 `null`。重开后从零等待新视频，不带入旧画面或旧累计数。 |
| 写入失败与恢复 | 使用下面的只读锁暂时锁住快照，在客户端再次保存；回到终端释放锁后重试 | 第一次明确显示“保存失败”，旧 JSON 保持完整，客户端仍能接收；释放锁后保存成功。 |

失败场景只锁定本轮生成的文件，不改目录权限。在另一个 PowerShell 中执行；保持它等待时回到客户端点击保存，然后回终端按回车释放：

```powershell
$snapshotPath = Join-Path (Get-Location) 'logs/manual-snapshot/link-snapshot.json'
$snapshotLock = [IO.File]::Open($snapshotPath, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
try { Read-Host '现在到客户端保存一次，看到失败后回此处按回车释放' }
finally { $snapshotLock.Dispose() }
```

JSON 的 `schema_version` 为 1，含带时区的本机采样时间与 UTC 时间；`semantics` 说明单位、最近 1000 ms 窗口、十进制字符串计数及 `null` 含义。各模块顺序采样，不是跨链路同一时刻的硬件测量。它不包含画面、原始报文、地址、机器人 ID、配置路径或自由错误文本；界面仍可查看详细错误。单文件最多 32 KiB，不是录包或回放文件。官方源/授权和机器人现场表现仍待实测。

自动复测从正常 Qt 启动入口使用独立端口，关闭自己的窗口及临时服务：

```powershell
.\simulator\.venv\Scripts\python.exe tests/check_link_snapshot.py --configuration Debug
```

## 结束测试

网页点“停止推流”，关闭自己打开的 Qt 窗口。若模拟器由你在本轮启动，再运行 `.\simulator\scripts\stop.ps1`。复用原来已在运行的服务时可以让它继续运行。

## 完整启动参数和排查

- [Windows 启动方式与全部参数](../../docs/planning/12_Build_and_Run.md#6-模拟器-windows-启动方式与全部参数)
- [检查、停止和日志](../../docs/planning/12_Build_and_Run.md#8-模拟器检查停止和运行日志)
