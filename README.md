# LabDesk · 电子实验室桌面终端

|        |                      |
| ------ | -------------------- |
| **中文** | [English](README.en.md) |

LabDesk 是一套面向电子实验桌的工具。RK3566 触屏可以独立处理扫码入库、元件查找、电路计算、资料阅读和日程提醒。Windows 上位机负责双端同步与资料投送，独立 Studio 用于远程编辑和运行板端代码。

系统由三部分组成：

| 组件              | 运行位置                           | 技术栈                  | 职责                                |
| --------------- | ------------------------------ | -------------------- | --------------------------------- |
| **Board** 板端    | RK3566 开发板（Ubuntu 22.04 ARM64） | Python 3.10 + PyQt5  | 触屏界面、SQLite 数据中心、蓝牙/HTTP 服务、元器件网页 |
| **Desktop** 上位机 | Windows x64                    | C++17 + Qt 6 Widgets | 采集电脑状态、同步音乐、编辑日程、远程改板端设置与外观       |
| **Studio** 开发终端 | Windows x64                    | Python 3.9 + PyQt5   | 通过 SSH / 蓝牙 / 串口远程开发板端，单文件运行与文件管理 |

板端是唯一的数据中心。Windows 关机或断开后，触屏和网页仍可独立工作。

![板端实机运行首页](docs/photos/device-home.jpg)

![上位机概览与音乐](docs/screenshots/desktop-overview.png)

| 板端首页                                 | 实验工作台                                  | 日常助手                                  |
| ------------------------------------ | -------------------------------------- | ------------------------------------- |
| ![](docs/screenshots/board-home.png) | ![](docs/screenshots/board-bench.png)  | ![](docs/screenshots/board-daily.png) |

| 语音助手                                    | 设备状态                                          | 元器件网页                                           |
| --------------------------------------- | --------------------------------------------- | ----------------------------------------------- |
| ![](docs/photos/voice-assistant.jpg)    | ![](docs/screenshots/board-device-status.png) | ![](docs/screenshots/web-inventory-desktop.png) |

**Studio 开发终端**

![Studio 开发终端](docs/screenshots/studio-terminal.png)

> 截图来自当前版本的实际界面，部分使用演示数据。更多截图见 [docs/screenshots/](docs/screenshots/)。

## 功能

### 元器件档案与网页

- **扫码入库**：GM65 扫码器扫立创二维码，自动匹配档案、追加入库记录；支持连续扫码批量入库。
- **网页管理**：手机或电脑浏览器访问板端，按库位筛选、搜索、查看详情、删除。登录用 4–12 位数字访问码。
- **资料自动补全**：后台从立创商城抓取商品图片、规格和手册，只接受官方 HTTPS 域名，PDF 上限 80 MiB。
- **语音查元件**：说「十 K 电阻」「零六零三 一百纳法」这类口语，程序先纠正同音字和中文数字，再推断类别、参数、封装后检索。
- **手工登记与历史**可在触屏或网页填写名称、封装、库位和数量。连续扫码会跳过重复标签，支持暂停和切换库位。档案显示最近一次入库数量，详情保留入库历史。

### 实验工作台与资料投送

- 从板端底栏进入「工作台」，在「电子工具」「智能查料」「资料查看」三个标签之间切换。也可从实验场景进入。
- 电子工具支持离线计算，包括电阻色环、贴片电阻和电容丝印、LED 限流、HEX/BIN/DEC/ASCII 转换。分压既能按输入和目标电压推荐阻值，也能按上臂、下臂和输入电压计算输出。可用计算结果查询现有元件档案与库位。
- 智能查料支持触屏、网页和语音使用同一套参数匹配规则，按器件类型、型号、数值和封装检索。
- Windows「资料投送」可发送 PDF、PNG/JPG、TXT 和 Markdown。优先使用可达的局域网，也支持蓝牙和断点续传。板端支持缩放和拖动 PDF 或图片，PDF 可翻页并依赖 `poppler-utils`。Markdown 渲染后显示，有网络时按需加载文档引用的网络图片到内存。

### 日常助手

- **番茄钟**：多套专注方案，精确到秒；专注期间到期的喝水、起身提醒延后到休息时合并。
- **日历与日程**：公历、农历、节假日、倒计日、每日专注统计；日程和待办双端同步。
- **离线编辑和补发**。Windows 离线保存日程和待办，重连后自动同步，有冲突时可选择版本。板端负责到期提醒，已过期的离线日程合并补发。Windows 右下角静音弹窗在前台全屏时跳过。
- **生活提醒**：喝水、起身活动独立开关，夜间免打扰，提示音量可调。
- **语音助手**：长按首页宠物唤起，可问天气、查库存、看设备读数、启动番茄钟。识别默认走板端本地模型，录音不上传；可选 DeepSeek API。删除日程和敏感设置需在触屏二次确认。

### 双机监控

- **Windows 侧**：CPU、内存、GPU、显卡温度、网络速率，以及 QQ 音乐播放状态和封面。
- **RK3566 侧**：CPU、GPU、NPU 实际负载（读 rknpu debugfs，不用恒为 100% 的 devfreq load）、内存、温度。
- 曲线保留最近 60 次采样，点卡片展开详情。
- 上位机可选择蓝牙优先、仅蓝牙或局域网模式。板端首页可播放、暂停或切换 QQ 音乐曲目，两端可分别调节 Windows 系统音量和板载喇叭音量。

### 智能首页与场景

- 首页根据电脑在线、离线、专注和夜间状态显示监控、今日安排、最近入库或专注倒计时。每日简报汇总天气与安排。
- 可在工作、实验、休息、睡眠四种场景之间切换。亮度和息屏位于独立的屏幕设置，默认手动亮度，可选择自动调光、定时息屏和触摸唤醒。
- 像素宠物会对电脑高负载、专注、夜间、天气和扫码成功作出反应。点击可看电子知识或提醒，并记录互动与成就。

### 外观与宠物

- 五套内置风格、五只内置宠物（只读），可自建风格和宠物并上传到板端。
- 自建项支持覆盖更新、一步撤销、恢复创建时的原图；内置项受服务端保护。
- 新风格用 `theme.json` + `background.png` 导入，规范见 [新建风格指南](docs/新建风格指南.md)。

### Studio 远程开发

- 通过网络 SSH 或独立蓝牙 RFCOMM 通道连接。板端以 LabDesk 主题弹出确认框，显示来源和八位核对码，60 秒未确认则拒绝。客户端校验板端 SSH 主机公钥，每台 Windows 电脑生成独立的加密密钥。
- 支持多标签交互终端、Tab 补全、文件上传下载、语法高亮、查找和替换。可运行或停止 Python、Shell 和单文件 C/C++，查看输出，并选择断线后是否继续运行。
- 新终端和一键运行的程序可指定 RK 屏幕 `:0` 或无界面运行。Debug 串口提供独立的原始命令行。

## 目录结构

```text
LabDesk-OpenSource/
├── board/              板端 PyQt5 界面、网页、数据库逻辑、systemd 配置
├── desktop/            Windows Qt/C++ 上位机源码与 CMake 配置
├── studio/             独立 PyQt5 开发终端与打包脚本
├── hardware/
│   ├── gm65-scanner/   GM65 扫码器外壳  + 深槽版桌面支架
│   └── screen-mount/   10.1 寸屏幕双轴可调挂件 + 使用到的MakerWorld模型
├── theme-example/      可导入的风格示例（theme.json + background.png）
├── config.example/     配对凭据与板端地址的配置模板
├── docs/               使用手册、实现方案、美术指南、截图、设计稿、提示音试听
├── release/            Windows x64 发布包
└── tests 位于 board/   21 个板端测试脚本
```

## 快速开始

### 1. 板端（RK3566）

屏幕用的是立创的10.1寸触摸屏，外壳的3D模型之后会放在MakerWorld 包括GM65扫描模块的外壳

系统基于泰山派 SDK修改过后的镜像：<https://github.com/CmST0us/tspi-linux-sdk>

所以需要用我自己重新编译的 Ubuntu 22.04 ARM64镜像，主要是重新调整了CPU GPU NPU DDR频率,同时加了虚拟串口和CH340的串口驱动。

系统镜像（百度网盘，提取码 `j8cf`）：[update-tspi-rk3566-user-v10-ext39-panfrost-linux-ubuntu--20261228-215508.img](https://pan.baidu.com/s/1_0C4X6nbCErs_cd2vz2OqA?pwd=j8cf)

用户名和密码都是neons

```sh
# 把 board/ 完整传到板端，进入其父目录后执行
cd board
sh install.sh
```

脚本把程序装到 `~/LabDesk`，安装依赖，配置桌面自启、BlueZ、OpenSSH 和 Studio 用户服务。执行完重新登录图形桌面即可启动。可重复执行以更新程序，已有 `data/`、`voice/` 和 `~/.ssh/authorized_keys` 会保留。

新安装使用空元器件库，可通过触屏或网页入库。更新时保留已有数据库。手动部署步骤、语音模型和板载蓝牙固件见 [板端手动配置](#4-板端手动配置) 与 [实现方案](docs/实现方案.md)。

### 2. 上位机（Windows）

下载并解压 [Windows x64 发布包](release/LabDesk-Windows-x64.zip)，运行 `runtime/LabDesk.exe`。包内含 Studio 和空配置模板，配对凭据需按 [发布版使用说明](release/使用说明.md) 自行生成。

**从源码构建**需要 C++17、CMake 3.21+、Ninja、Qt 6.8.3（Widgets / SerialPort / Network）和 MinGW 13.1：

```powershell
Set-Location desktop
# 先按你的环境修改 CMakePresets.json 和 CMakeLists.txt 里的 Qt、编译器、Ninja 路径
cmake --preset qt-mingw
cmake --build --preset qt-mingw
```

构建产物在 `desktop/build/`，构建后自动调用 `windeployqt` 收集 Qt 运行库。

### 3. Studio 开发终端

```powershell
Set-Location studio
conda activate PyQt          # Python 3.9 + PyQt5 环境
python -m pip install -r requirements.txt
python studio.py             # 或 ./build.ps1 生成 dist/LabDeskStudio
```

首次连接前在 `studio/board.json` 填板端用户名和地址，在 `studio/hosts` 填核验过的板端 SSH 主机公钥。

### 4. 板端手动配置

`install.sh` 已覆盖大部分步骤，以下是按需补充的部分。

<details>
<summary>基础依赖</summary>

```sh
sudo apt update
sudo apt install python3 python3-pyqt5 python3-requests python3-psutil \
  python3-serial python3-pil python3-dbus python3-gi bluez dbus \
  fonts-noto-cjk x11-xserver-utils rsync
```

| 按需安装                                    | 用途                     |
| --------------------------------------- | ---------------------- |
| `poppler-utils`                         | 工作台 PDF 预览（`pdftoppm`） |
| `alsa-utils`、`pulseaudio-utils`         | 麦克风录音、提醒播放、音量控制        |
| `openssh-server`、`python3-cryptography` | Studio 板端开发连接          |
| `gcc`、`g++`                             | Studio 在板端编译单文件 C/C++  |
| `avahi-daemon`、`avahi-utils`            | 发布 `.local` 局域网名称      |

</details>

<details>

<summary>接通网页、上位机和扫码器</summary>

| 入口         | 配置方法                                              |
| ---------- | ------------------------------------------------- |
| 元器件网页      | 同一可信局域网内访问 `http://<板端IP>:8765/`，用板端「设置」里的网页访问码登录 |
| Windows 同步 | 配对 RK 后运行上位机，选择系统分配的传出蓝牙 COM 端口。板端运行时注册 SPP 通道 12 |
| GM65 扫码    | USB 虚拟串口，115200、8N1。板端用户需在 `dialout` 组            |

上位机配对凭据：在板端执行 `cd ~/LabDesk && python3 -c 'from core import get; print(get("monitor"))'`，把输出那一行存到 Windows 的 `config/monitor.key`。此凭据独立于网页访问码和 Studio 的 SSH 密钥。

</details>

<details>

<summary>本地语音（可选）</summary>

模型单独放在 `~/LabDesk/voice/`，不随仓库分发：

- `sherpa-onnx-paraformer-zh-small-2024-03-09/`（约 82 MB，默认，录音不上传）
- `vosk-model-small-cn-0.22`（离线回退）
- `speech/usr/bin/espeak-ng`（本地朗读，需保留配套语言数据和动态库）

ARM64 依赖为 sherpa-onnx 2.0.4、vosk 0.3.45、lunar_python 1.5.0。

</details>

<details>

<summary>启用 Studio 连接服务</summary>

```sh
sudo systemctl enable --now ssh
mkdir -p "$HOME/.config/systemd/user"
install -m 644 "$HOME/LabDesk/labdesk-terminal.service" "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now labdesk-terminal.service
```

需保持图形登录会话，以便板端显示连接确认。

</details>

### 5. 配置模板

把 [config.example/](config.example/) 里需要的文件复制到仓库根目录的 `config/` 并填入实际值。`config/` 已被 `.gitignore` 排除。

## 硬件

| 项目  | 说明                                              |
| --- | ----------------------------------------------- |
| 开发板 | RK3566，Ubuntu 22.04 ARM64，10.1 寸 1280 × 800 触摸屏 |
| 扫码器 | GM65，USB 虚拟串口 115200 8N1，上位机命令触发                |
| 蓝牙  | 板载控制器，需 BlueZ；A2DP 音频输出 + SPP 数据通道              |
| 麦克风 | 板载，ALSA `plughw:0,0`，单声道 16 kHz S16_LE          |

3D 打印结构件（PLA，单位 mm）：

- **[GM65 扫码器外壳](hardware/gm65-scanner/)**：四颗 M2 螺丝固定，配 30° 深槽版桌面支架。
- **[屏幕双轴挂件](hardware/screen-mount/)**：俯仰和转向各 ±30°，手拧旋钮独立锁紧，适配已有层板夹。

![GM65 扫码器外壳与深槽版支架](docs/photos/gm65-enclosure.jpg)

两套结构件都提供 STL、SolidWorks 源文件和参数化生成脚本，附装配说明和打印参数。

## 测试

板端 21 个测试脚本使用临时数据库，覆盖入库、扫码、网页鉴权、主题、同步、语音助手等：

```sh
cd ~/LabDesk
python3 test_lab.py          # 入库
python3 test_batch.py        # 连续扫码
python3 test_web.py          # 网页会话
python3 test_sync.py         # 双端同步
python3 test_themes.py       # 主题与外观
python3 test_assistant.py    # 语音助手（模拟接口，不消耗额度）
```

Windows 上位机自检：

```powershell
runtime\LabDesk.exe --self-test --preview   # 生成 check.txt、preview.png、settings.png
runtime\LabDesk.exe --link-check            # 需先退出常驻实例
```

## 文档

| 文档                                 | 内容                     |
| ---------------------------------- | ---------------------- |
| [使用与排障手册](docs/使用与排障手册.md)         | 各功能操作步骤、蓝牙/音频/息屏排障     |
| [实现方案](docs/实现方案.md)               | 架构、数据流、通信协议、部署维护、测试与回退 |
| [美术交接指南](docs/美术交接指南.md)           | 背景与宠物素材规范、界面避让区域、提示词   |
| [新建风格指南](docs/新建风格指南.md)           | `theme.json` 格式与导入流程   |
| [日常助手与综合监控](docs/实现方案.md#日常助手与综合监控) | 提醒、同步与语音依赖             |
| [Studio 使用说明](studio/使用说明.md)      | 开发终端连接与操作              |
| [发布版使用说明](release/使用说明.md)         | 发布包配置步骤                |

## 安全须知

- 网页、局域网监控和外观上传都走**明文 HTTP**，仅限可信局域网使用，不要把 80 或 8765 端口暴露到公网。
- 板端是数据中心，数据库、访问码、配对凭据、API Key 都只存在板端。更新前先备份整个 `data/`。
- Studio 每台电脑的密钥由 DPAPI 加密后保存在程序旁的 `keys/`，换电脑请用原始发布包，不要复制 `keys/`。
- 语音助手可选 DeepSeek API，此时录音和提问文字会发送到 DeepSeek，不要口述密钥。

## 第三方与许可

本项目以 [GNU GPL v3.0](LICENSE) 发布。仓库内包含的第三方组件：

| 组件                          | 许可         | 位置                                         |
| --------------------------- | ---------- | ------------------------------------------ |
| jsQR                        | Apache-2.0 | `board/jsQR.js`、`board/LICENSE-jsQR.txt`   |
| pinyin-data（mozillazg）      | MIT        | `board/py.json`、`board/LICENSE-pinyin.txt` |
| Qt 6、PyQt5、PyInstaller 及运行库 | 各自许可       | 仅在发布包中分发                                   |

`board/sounds/` 的三段提示音随仓库提供（原创旋律与 TTS 配音预混，MP3 试听版在 `docs/audio-preview/`）。重新分发前请确认所用配音引擎的授权条款，或替换为你自己的音频；文件缺失时程序回退到系统提示音。

天气数据来自中央气象台（城市表 `board/weather_cities.json`），无法匹配时回退 Open-Meteo；自动定位使用 ipwho.is。元器件资料来自立创商城公开页面。
