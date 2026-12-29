# 发行包组件与来源

发行包的 `licenses` 目录保留以下上游文本和软件物料清单。版本以同包 `release-manifest.json` 为准。源工程的 `cmake/Protobuf.cmake` 和 `cmake/PahoMqtt.cmake` 同时给出归档地址及校验值。

| 组件 | 作用与来源 | 本目录下的材料 |
| --- | --- | --- |
| Qt 6.11.2 | 窗口、QML、网络、多媒体等动态库及插件。Copyright (C) The Qt Company Ltd. and other contributors. | `Qt` 下含各模块随工具链提供的 SPDX 清单及 GNU GPL v3、LGPL v3、LGPL v2.1 文本。按模块查 `licenseDeclared`、`licenseConcluded`、`copyrightText` 和 `downloadLocation`。 |
| Qt Multimedia 所带媒体依赖 | Qt 的模块清单另列 FFmpeg 7.1.3 等依赖，与外部解码进程分别维护。 | `Qt/qtmultimedia-6.11.2.spdx.json` 和实际部署文件表 |
| MinGW-w64 / GCC 13.1.0 | C++、异常处理和线程运行库，使用匹配 Qt 的工具链。 | `MinGW/gcc`、`MinGW/mingw-w64`、`MinGW/winpthreads`，包括 GCC 运行库例外条款 |
| [Abseil 20240722.0](https://github.com/abseil/abseil-cpp/tree/20240722.0) | Protobuf 使用的静态依赖 | `Abseil/LICENSE`、`AUTHORS` |
| [Protocol Buffers v29.3](https://github.com/protocolbuffers/protobuf/tree/v29.3) | 本机构建的协议运行库。生成器只在构建时使用。 | `Protobuf/LICENSE`，另附 `Protobuf/utf8_range/LICENSE` |
| [Eclipse Paho MQTT C v1.3.15](https://github.com/eclipse-paho/paho.mqtt.c/tree/v1.3.15) | 异步 MQTT，随客户端静态链接 | `Paho/LICENSE`、`NOTICE`、`epl-v20`、`edl-v10` 等原件 |
| [FFmpeg 9.0.2 Essentials](https://github.com/FFmpeg/FFmpeg/commit/946fcce07b) | Gyan.dev 提供的 64 位独立可执行文件。客户端通过管道把 HEVC 交给 `runtime/ffmpeg/ffmpeg.exe`。 | `FFmpeg/LICENSE` 和 `README.txt`，含 GPL v3、源代码版本和构建选项 |
| RM26 场地底图与界面部件 | Fudan University EGA Team。来自 RM26 提交 `e291f2f65f5a5924509e4e2fe1b148ff9d4b24af` 的 `sim/server/static/minimap_bg.png` 与 `resources/images` 的步兵头像、计时板、金币图标、基地条、前哨、队列部件与本机头像血条，沿用上游素材台账中的公开许可记录。 | `FieldMap/LICENSE` 和 `FieldMap/upstream-public-assets.json`。客户端嵌入图像，不运行模拟器。选机背景取自本项目生成的设计图。 |

Qt 主模块作为独立动态库加载，便于调试和替换兼容版本。Qt 模块源码位置与版本见随附 SPDX 清单。GNU 许可文本取自配套 GCC 发行目录，Qt 模块和第三方组件各自的许可选择见对应 SPDX。清单覆盖工具链中的整个模块，实装文件以本包的文件清单为准。

本资料用于队内联调时追溯来源。向队外分发、变更组件或替换 FFmpeg 构建时，请按实际版本复核许可、相应源码提供方式和原始声明，并重新生成版本清单。
