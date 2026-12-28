# 从源码构建 Windows 客户端

已拿到独立 Release 包时直接运行其中的 `RM27_Client.exe`。下面的步骤用于修改源码和重建程序。公共预设 `client-release` 无需个人预设、Python、模拟器或预装的 Protobuf。

## 准备 64 位工具链

使用 Qt 的 MinGW 版本，Qt、编译器和运行库保持配套。本次构建组合为 Qt 6.11.2 MinGW 64 位、MinGW 13.1.0、CMake 3.30.5 和 Ninja 1.12.1。Qt 组件包括 Core、Network、Gui、Qml、Quick、QuickControls2、Multimedia、Concurrent 和部署工具。项目最低要求见根目录 `CMakeLists.txt`。图传需要支持 HEVC 解码的 FFmpeg 可执行文件。

拿到源码交接包后，解压 `*-source.zip`，找到含 `CMakeLists.txt` 的源码根目录。离线构建时，先将 `*-dependencies.zip` 解压到该目录的 `build` 下，确认有 `build/dependency-downloads` 和下文三个归档。工具链需另行准备。独立运行包已经包含运行库。

在源码根目录打开 PowerShell。按本机实际安装位置替换下列路径，建议源码和构建目录使用较短的绝对路径，给依赖工程的中间文件留出空间。

```powershell
$qtBase = 'D:\Qt6'
$env:RM27_QT_ROOT = "$qtBase\6.11.2\mingw_64"
$env:RM27_MINGW_ROOT = "$qtBase\Tools\mingw1310_64"
$env:RM27_NINJA_ROOT = "$qtBase\Tools\Ninja"
$cmake = "$qtBase\Tools\CMake_64\bin\cmake.exe"
$ffmpegBin = 'D:\ffmpeg\bin'
$env:PATH = "$env:RM27_QT_ROOT\bin;$env:RM27_MINGW_ROOT\bin;$env:RM27_NINJA_ROOT;$ffmpegBin;$env:PATH"

& $cmake --preset client-release
if ($LASTEXITCODE) { throw 'CMake configure failed' }
& $cmake --build --preset client-release --parallel 6
if ($LASTEXITCODE) { throw 'Client build failed' }
.\build\client-release\bin\RM27_Client.exe
```

用同一个终端启动，便于加载匹配的 Qt、MinGW 和 FFmpeg。这里的 `bin` 目录只供开发，分发请使用打包后的完整目录。修改代码后重跑构建命令即可。若替换编译器或 Qt 版本，请使用新的构建目录。Windows 会锁定正在运行的程序，重新链接前先退出该程序。

## 依赖与离线构建

- 第一次配置从固定来源取依赖，按 `cmake/Protobuf.cmake`、`cmake/PahoMqtt.cmake` 的 SHA-256 校验后构建静态库。默认下载缓存为 `build/dependency-downloads`。Qt、MinGW、CMake、Ninja、FFmpeg 由工具链另行提供。
- 离线时把已有的 `abseil-20240722.0.tar.gz`、`protobuf-v29.3.tar.gz`、`paho-mqtt-c-v1.3.15.tar.gz` 放进该缓存目录，或配置时追加 `"-DRM27_DEPENDENCY_DOWNLOAD_DIR=D:/rm27-cache"`。保留原始文件名和字节。校验失败时重新取得相同版本的原始归档。
- CMake 由本次编译的 `protoc` 从 `libs/protocol/proto/rm27_base.proto` 生成 C++，输出在构建树的 `libs/protocol/generated`。改字段先核对本季定义，再改源文件和对应编解码，勿直接改生成代码。
- 工程入口 `apps/client/ClientApplication.cpp` 负责组合会话。配置在 `libs/config`，MQTT 和 UDP 在 `libs/transport`，组帧解码在 `libs/video`，业务规则在 `libs/domain`，操作流程在 `libs/application`，[UI 数据和视频](UiData.md)与[操作接口](Operations.md)在 `libs/presentation`。应用资源从 `apps/client/client.qrc` 进入可执行文件。

## 开发入口与样例

- 在 VS Code 中打开仓库根目录。先从 `CMakeUserPresets.json.example` 复制出 `CMakeUserPresets.json`，填写本机工具路径并安装 Qt Test。本机预设使用 `build/local-debug` 和 `build/local-release`，与公共发行预设分开。
- 有 VS Code Task Buttons 时用状态栏的「构建」「运行」和「裁判模拟器」。也可以从「终端 → 运行任务」选择对应的 `RM27` 任务。「构建」只编译所选版本的客户端及其依赖，默认快捷键 Ctrl+Shift+B 构建 Debug。「运行」会先增量构建，直接选 Debug 或 Release 即可，日志放在仓库的 `logs/`。
- 正式和模拟共用[选机页](Start.md)。默认预选正式，确认前不联网。模拟联调时另选「裁判模拟器 → 启动模拟器」，在[控制台](http://127.0.0.1:8000/)选数据和视频。只有模拟器需要 Python，见[模拟器说明](../simulator/README.md)。
- 命令行运行用 `.\scripts\run.ps1 -Configuration Release`，已有构建可加 `-SkipBuild`。只构建客户端用 `.\scripts\build.ps1 -Configuration Release -ClientOnly`，省略 `-ClientOnly` 可同时构建检查工具。
- 仅在开发排查时使用 `--config` 或启动脚本的 `-ConfigFile`。正式和模拟样例都要经过选机页。只有环境、席位、编号全部匹配且本机尚未保存设置时，样例才提供连接、视频与窗口参数，不能导入许可。登记许可要用「高级设置」。无效样例会阻止确认，请核对文件或无参数启动。
- `.\scripts\run.ps1 -Configuration Release -SkipBuild -ConfigFile configs/preview.example.json` 使用离线心跳预览。它不连接设备或模拟器，不作为实际数据的验收依据。

## 从提交制作独立发行包

在 Git 工作区使用上面的工具链环境。先完成一次公共预设配置以准备 `build/dependency-downloads`，已有缓存则直接使用。准备与[组件清单](ThirdParty.md)相符的完整 FFmpeg 解压目录，须含 `bin/ffmpeg.exe`、`README.txt`、`LICENSE`。在仓库根目录运行下列命令，输出位置要使用新的目录名。

```powershell
.\scripts\package.ps1 -Revision HEAD -CMake $cmake -FfmpegRoot 'D:\ffmpeg' -OutputDirectory '.\build\handoff-01' -Jobs 6
```

- `-Revision` 可换成本仓库已确认的提交号。脚本用 `git archive` 取指定提交，解压源码与依赖后再构建。工作区未提交改动和个人预设不会进入客户端。默认的三个缓存都按所选版本中的 SHA-256 核对，也可用 `-DependencyCache` 指定其他目录。
- 构建中间文件在 `build/pkg-*`。构建或交付失败会停止并保留现场，确认原因后另选输出目录。交接时核对三个 ZIP、`source-manifest.json` 和 `SHA256SUMS.txt`，保留完整交付目录。
- `*-win64.zip` 用于直接运行，解压后看 `handbook/Start.md`。`*-source.zip` 是完整源码。`*-dependencies.zip` 解压到源码的 `build` 目录会生成 `dependency-downloads`。`source-manifest.json` 给出源码提交与缓存校验依据。`SHA256SUMS.txt` 记录三个 ZIP 和源码清单的摘要，可用 `Get-FileHash -Algorithm SHA256` 比对。
- 发行包内的 `release-manifest.json` 含真实提交号、版本和除清单本身外的文件摘要。清单第 2 版的 `entryPoint` 指向 `RM27_Client.exe`，`defaults.autoConnect` 为假，席位和编号均为空。构建版本为工程版本加提交号前 12 位。普通源码构建显示 `+local`。
- 交接前在含中文和空格的新目录完整解压，脱离开发工具环境，无参数打开主程序。应看到正式、红方、未选对象和「未连接」。保留此前各版的独立目录和相应设置，详见[离线回退](Start.md#离线回退)。
