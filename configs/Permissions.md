# 操作许可

保留样例原件，复制到个人配置后再填写。只有在确认本席、编号和操作已获授权后才加入相应操作名。省略整个 `permissions` 时仍可正常接收，业务发布全部关闭。步兵和预览不填写这一节。

下面是指挥席红 6 的最小配置。操作清单为空。如只获准发指挥标记，可将空数组换成 `["mapClick"]`。更换席位或编号要重新核对许可，不能沿用旧清单。

```json
{
  "mode": "official",
  "seat": "commander",
  "mqtt": { "robotId": 6 },
  "permissions": { "robotId": 6, "actions": [] }
}
```

| 席位与接入编号 | 配置名 | 用途 |
| --- | --- | --- |
| 重装 1 或 101 | `customControl` | 重装控制器 |
| 重装 1 或 101 | `assembly` | 装配 |
| 重装 1 或 101 | `exchange17mm` | 17 mm 普通兑换 |
| 重装 1 或 101 | `exchange42mm` | 42 mm 普通兑换 |
| 重装 1 或 101 | `confirmRespawn` | 确认免费复活 |
| 重装 1 或 101 | `immediateRespawn` | 付费立即复活 |
| 重装 1 或 101 | `remoteAmmo17mm` | 17 mm 远程补弹 |
| 重装 1 或 101 | `remoteAmmo42mm` | 42 mm 远程补弹 |
| 重装 1 或 101 | `remoteHeal` | 远程回血 |
| 指挥 6 或 106 | `mapClick` | 大地图指挥标记 |
| 指挥 6 或 106 | `sentryMode` | 哨兵控制方式 |
| 指挥 6 或 106 | `sentryControl` | 哨兵干预 |
| 指挥 6 或 106 | `dartTarget` | 选择飞镖目标 |
| 指挥 6 或 106 | `dartGate` | 飞镖闸门 |
| 指挥 6 或 106 | `dartLaunch` | 飞镖发射确认 |

程序按[操作清单](../libs/domain/OperationGrants.h)逐项核对。配置名区分大小写，未知、重复、跨席和编号错配都阻止启动连接。切换 `official` 与 `simulation` 不改变清单。

此处记录的是本机允许发起的操作范围。实际操作还要满足身份、阶段、数据时效和业务条件，结果以裁判系统或设备反馈为准。收到数据或 MQTT 确认都不能证明已获得操作权限。通用键鼠、步兵性能选择和机关激活沿用官方侧入口。

## 重装单次输入

在已获准且已隔离机械动作的环境，给重装本机配置登记 `customControl`。等本席身份、正局号、比赛阶段和未暂停状态有效，在总览输入十六进制字节，点“核对字节”，比对长度与内容后点“确认发送一次”。留空代表显式零字节，不能夹杂非十六进制字符或超过 60 字节。修改、失焦或换局须重新核对。

UI 可先调 `inspectHeavyControl(hex)`，再在 `canSendHeavyControl` 有效且操作手确认后调用 `sendHeavyControlOnce(draftContext, hex)`，读取返回说明。手动提交不排队，不重试。不得将未确认格式的字节直接用于机器人动作。
