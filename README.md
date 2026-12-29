# P2425D 控制中心 · 岛仔插件

给 Dell P2425D 显示器做的一套桌面控制方案，现在是 **[岛仔 Daozai](https://github.com/Renly1994/xiaotang-daozai) 的插件**，同时保留完整的桌面控制中心，并新增了像岛仔一样吸附屏幕边缘、悬停展开的极简**桌面浮条版**：

| 组成 | 位置 | 作用 |
| --- | --- | --- |
| **岛仔插件** `P2425D 显示控制` | `daozai-plugin/`、`dist/p2425d.display-control-1.1.0.zip` | 岛仔里的独立状态页 + 可点击的岛上常驻亮度读数，点击调整亮度/对比度/锐度、切换色彩预设和场景、二次确认切换显示器接口；桥接离线时可用已授权本机应用一键启动 |
| **本机桥接** `P2425D Bridge.exe` | `dist/P2425D Bridge.exe` | 只监听 `127.0.0.1:39779` 的 HTTP 服务，把岛仔的本机回环读取/点击动作转成 dxva2 DDC/CI 读写 |
| **桌面控制中心** `P2425D Control.exe` | `dist/P2425D Control.exe` | 深色桌面应用（PySide6），包含概览/画面/色彩/场景/输入与系统/诊断六个页面；启动时自动内置桥接，关闭窗口后驻留托盘继续为插件服务 |
| **桌面浮条（Edge 版）** `P2425D Edge.exe` | `dist/P2425D Edge.exe` | 像岛仔一样吸附屏幕边缘的极简浮条：收起是一条细胶囊，鼠标移入展开亮度/对比度/锐度、预设、场景与显示器接口切换，移开自动收回；同样内置岛仔桥接 |

三者使用同一套经过 P2425D 真机校验的 DDC/CI 逻辑：**每次写入都等待面板处理并回读实际值**；对比度下限 25、RGB 增益下限 30、锐度按 10 吸附，均已在本机实测。

> **下载可执行文件**：仓库源码不包含 `dist/*.exe` 二进制（约 46 MB/个）；请到本仓库的 **Releases** 下载 `P2425D.Control.exe`、`P2425D.Edge.exe`、`P2425D.Bridge.exe`（GitHub 会把文件名中的空格显示为点，可直接运行，也可改回空格后放到 `dist/` 目录），或运行 `build.bat` 自行构建。`dist/test-market/` 和插件 ZIP 保留在仓库中，可直接用于下面的本地测试集市步骤。

![岛仔插件画布预览](assets/screenshots/plugin_online.png)

> 上图为插件脚本输出的自绘画布经仓库内预览器渲染的效果（[tools/preview_plugin_canvas.py](tools/preview_plugin_canvas.py)），不是岛仔窗口截图；真实宿主中的皮肤、字体和间距由岛仔决定。

---

## 一、在岛仔里使用（插件）

### 环境

- Windows 10 / 11 x64，Dell P2425D 通过 HDMI 或 DisplayPort **直连**电脑（扩展坞/转接器可能拦截 DDC/CI）。
- [岛仔 Daozai](https://github.com/Renly1994/xiaotang-daozai/releases/latest) **v0.6.75 或更新**（本机动作代理与回环写入从该版本提供；本插件 v1.1.0 已在 **v0.6.81 正式版**用 `--plugin-test` 校验通过，并利用新版宿主的 `apps.launch` 与本机应用拖放能力）。

### 安装步骤

1. **启动桥接**（任选其一，保持运行）：
   - 双击 `dist/P2425D Control.exe`：桌面控制中心启动后自动启动桥接；点击关闭窗口会最小化到系统托盘，桥接继续工作。
   - 双击 `dist/P2425D Edge.exe`：桌面浮条启动后同样内置桥接，悬停展开、移开收回，常驻屏幕边缘。
   - 或者只运行 `dist/P2425D Bridge.exe`：一个命令行窗口，显示监听地址；最小化即可。
2. **安装插件**（任选一种）：
   - **本地插件**：岛仔 → 设置 → 插件 → 已安装 → **开发者工具** → **安装本地插件…**，选择 `daozai-plugin\plugin.json`。
   - **本地测试集市**：同一位置点 **导入测试集市目录…**，选择 `dist\test-market\catalog.json`，再到插件的「本地测试」分类里安装「P2425D 显示控制」。
   
   然后在「已安装」里打开「P2425D 显示控制」的开关。
3. **授权本机数据源**：在 设置 → 插件 → 已安装 找到「P2425D 显示控制」，打开它的授权/详情，确认：
   - 读取地址：`http://127.0.0.1:39779/p2425d/status`（清单已用 `loopbackDefaultUrl` 预填）
   - 写入路径：`POST /p2425d/action`（清单 `writeSources` 已声明）
   - 本插件不要求配对凭据（`loopbackBearer` 未启用）。
4. **可选：添加本机应用（一键启动桥接）**：把 `P2425D Edge.exe` 或 `P2425D Bridge.exe` 拖到展开的插件页（或到插件设置页的「本机应用」添加）。之后桥接未运行时，离线画布会显示「启动 …」按钮，点击即可让岛仔启动它。
5. **打开页面**：在岛仔里打开「P2425D 显示控制」状态页（若没出现，到 设置 → 页面管理 → 状态详情 启用它）。  
   在插件设置页（设置 → 页面管理 → 状态详情 → P2425D 显示控制）打开「在岛上常驻显示」，收起后会在岛上看到 `☀ 亮度 59% · 标准`；在支持常驻主点击的岛仔版本中，点击这个小胶囊会直接打开插件页。

> 首次启用、修改权限或更新插件后，如果页面提示未授权或离线，请重新确认上面的数据源授权，并确认 `http://127.0.0.1:39779/p2425d/status` 能返回 JSON。也可以在浏览器直接打开该地址确认桥接是否在运行。

### 插件能做什么

| 区域 | 操作 | 实际写入 |
| --- | --- | --- |
| 亮度 | `−` / `+` | 每次 ±5%，范围 0–100，到边界自动禁用 |
| 对比度 | `−` / `+` | 每次 ±5%，P2425D 在 DDC 下下限为 25 |
| 锐度 | `−` / `+` | 每次 ±10，与面板步进一致（0–100） |
| 色彩预设 | 标准 / 电影 / 游戏 / 暖色 / 冷色 / 自定义 | 合并 `0xDC`（图像模式）与 `0x14`（色温），用只读 `0xE2` 确认生效 |
| 一键场景 | 日间办公 / 阅读时光 / 影音之夜 / 深夜护眼 | 依次写入色彩预设、亮度、对比度、锐度四项并逐项回读 |
| 显示器接口 | 顶栏并排「DP」「HDMI」两个接口按钮（当前接口高亮）→ 原生「确认切换 / 取消」按钮 | 点击非当前接口只显示确认（不发 POST）；确认后 `{"action":"input","code":15\|17}` 写入 `0x60` 并回读 |

- 页面可见或常驻显示时每 5 秒读取一次状态；后台自动降为至少 60 秒。
- **岛仔限制每个插件每分钟最多 10 次本机 POST**，所以「− / +」一次点击就是一次写入，不是拖拽滑条；达到 10 次后会提示提交过快，等一分钟即可。
- **离线一键启动**：声明了 `apps.launch` 后，用户拖入/添加的 `P2425D Edge.exe` 或 `P2425D Bridge.exe` 会出现在离线画布上；桥接未运行时点击「启动 …」由岛仔启动该应用并自动等待刷新。没有添加应用时，离线画布会提示把 EXE 拖到本页。
- **错误分类更准确**：区分「桥接未连接」「显示器未响应」「桥接返回异常」「等待授权」「写入没有送达」以及正在启动桥接，给出的排查步骤各不相同。
- 插件不提供待机/关机、恢复出厂设置和 OSD 语言（这些操作保留在桌面控制中心里，避免在岛上误触导致黑屏）。更多细节见 [daozai-plugin/README.md](daozai-plugin/README.md)。

---

## 二、桌面控制中心

![概览页](assets/screenshots/overview.png)

六个页面：

- **概览**：矢量显示器实时预览（亮度与色彩预设变化会直接反映在预览上）、亮度/对比度快速控制、四组场景速选，以及需要用显示器摇杆调整的 OSD 专属项目提示。
- **画面**：亮度、对比度、锐度三个大控制卡片；下方「参数范围对照」与「调校建议」。
- **色彩**：六个色彩预设卡片（点击即写入并回读 `0xE2`）、RGB 三通道增益（调整会自动切到「自定义」预设）、加色混合预览与色偏修正提示。
- **场景**：四组内置场景 + 保存/删除本机自定义场景（存于 `%APPDATA%\P2425D Control\settings.json`）。
- **输入与系统**：DisplayPort / HDMI 输入源切换（需确认，提示黑屏风险）、OSD 语言（8 种）、待机/关机、重置亮度对比度/颜色/恢复出厂设置（均需再次确认，危险操作默认焦点在「取消」）。
- **诊断与信息**：型号、输入源、当前时序（2560 × 1440 @ 100 Hz）、当前预设；实时 VCP 读数表（21 项）、CAPABILITIES 原文、复制与导出 JSON 诊断文件。

| 画面 | 色彩 |
| --- | --- |
| ![画面页](assets/screenshots/picture.png) | ![色彩页](assets/screenshots/color.png) |
| **场景** | **输入与系统** |
| ![场景页](assets/screenshots/scenes.png) | ![输入与系统页](assets/screenshots/system.png) |
| **诊断与信息** | **岛仔插件画布（离线态）** |
| ![诊断页](assets/screenshots/diagnostics.png) | ![离线画布](assets/screenshots/plugin_offline.png) |

### 使用桌面程序

```bat
dist\P2425D Control.exe
:: 或者双击 run_gui.bat / run_bridge.bat
```

- 也可以从源码运行：`python -m pip install -r requirements.txt` 然后 `python main.py`（桥接：`python bridge_main.py`）。
- 快捷键：`F5` 重新扫描并同步；`Ctrl+1`…`Ctrl+6` 切换六个页面。
- 关闭窗口会最小化到系统托盘（可在托盘菜单快速「亮度 ±10%」或「退出」）；如不希望驻留托盘，可设环境变量 `P2425D_NO_TRAY=1`。
- 启动参数：`--version` 输出版本；`--no-bridge` 不启动内置的岛仔桥接；环境变量 `P2425D_BRIDGE_PORT` 可改变桥接端口（需同步修改插件清单的 `loopbackDefaultUrl`/预填地址）。
- 展开「岛仔」插件页前，先运行任意桌面程序（`P2425D Control.exe` / `P2425D Edge.exe`）或 `P2425D Bridge.exe` 即可。

### 桌面浮条版（Edge）

给想要「像岛仔一样吸在屏幕边缘、界面更简洁」的场景准备的第二个图形版本：

```bat
dist\P2425D Edge.exe
:: 或双击 run_edge.bat；源码运行：python edge_main.py
```

| 收起（一条细胶囊） | 展开（悬停后） |
| --- | --- |
| ![浮条收起](assets/screenshots/edge_collapsed.png) | ![浮条展开](assets/screenshots/edge_expanded.png) |
| **吸附在屏幕底部（展开）** | **吸附在屏幕左侧（展开）** |
| ![底部吸附](assets/screenshots/edge_expanded_bottom.png) | ![左侧吸附](assets/screenshots/edge_expanded_left.png) |

- **自由移动位置**：按住**收起胶囊**，或展开后按住**顶栏 / 卡片空白处**，可以把浮条拖到屏幕上的任意位置；松开鼠标后自动吸附到最近的屏幕边缘，并停在拖动的位置（不再强制居中）。之后每次悬停展开、移开收起都以同一位置为中心。吸附边、沿边位置、所在屏幕和固定状态都会记住；菜单里的「回到边缘中间」可随时复位居中。
- **吸附边缘**：默认停靠在主屏顶部居中；也可以右键浮条（或点右上角 `⋯`）在「吸附到屏幕边缘 → 顶部 / 底部 / 左侧 / 右侧」中切换（切换后居中，可再拖动）。吸附后卡片可见边缘与屏幕边缘**齐平贴合**（阴影透明边距放到屏幕外，不再留空隙）；顶部贴靠屏幕最上沿，底部贴靠任务栏上沿，左右贴靠屏幕左右边。「移到鼠标所在屏幕」可把浮条移到另一块屏幕。
- **悬停展开、移开收回**：收起时是一枚 **148×28 逻辑像素**的**白色半透明胶囊**（透出桌面背景，文字与徽标切换为深色以保证可读性），显示小图标、状态点、亮度百分比，以及右侧的「滤镜」**系统颜色滤镜开关**和**当前接口快捷按钮**（`HDMI` / `DP`）。鼠标在胶囊主体**停留约 0.45 秒**才会平滑展开为深色卡片面板（快速划过不会误触发），移开约 0.5 秒自动收回并恢复白色胶囊；拖动滑条或浮条时不会误收起。
- **缩略条上快速切换接口**：收起状态下把鼠标移到右侧接口徽标上不会展开面板，点击徽标即可弹出确认并快速切换到下一个显示器接口（P2425D 为 HDMI ↔ DisplayPort），无需先展开浮条。确认时徽标会先显示目标接口（如 `DP`），写入完成或失败后恢复为实际回读的当前接口。
- **快速开关系统颜色滤镜**：**收起胶囊上**有一个「滤镜」快捷按钮（长度与 HDMI 徽标相近略长，悬停其上不会展开胶囊，点击直接切换），**展开面板顶栏**也有「滤镜」按钮，一键开启/关闭 Windows 辅助功能颜色滤镜（与 `Win+Ctrl+C` 等效）。开启时按钮呈琥珀色高亮，底部状态行会提示「系统颜色滤镜已开启（灰度）」或「已关闭」；右键/托盘菜单里也有「开启/关闭系统颜色滤镜」。状态从注册表实时回读，即使你用系统快捷键切换，浮条也会在展开/定时刷新时同步。需要 Windows 设置 → 辅助功能 → 颜色滤镜 中保持「允许使用快捷键启动/停止颜色滤镜」开启（本机默认已开启）。
- **固定展开**：点图钉（或菜单里的「固定展开」）后一直保持展开，适合当作常驻小面板；再次点击取消。
- **更简洁的控件**：只保留最常用的 亮度 / 对比度 / 锐度 三个滑条、六个色彩预设胶囊、四个一键场景胶囊，以及底部的 **显示器接口切换**（DisplayPort / HDMI，当前接口高亮显示；点击其他接口会先弹出确认并提示黑屏风险，确认后才写入 `0x60`）。RGB 增益、OSD 语言、电源、自定义场景、诊断导出仍在完整版里。
- **视觉**：参考岛仔状态页的深色圆角卡片 + 彩色状态点 + 分块小卡片；展开面板 392 逻辑像素宽，收起只留小胶囊，不抢桌面。无边框、置顶、不占任务栏（`Qt.Tool`）。
- **右键菜单与托盘**：右键浮条卡片/胶囊（或点右上角 `⋯`）可 固定展开、切换吸附边、回到边缘中间、移到鼠标所在屏幕、重新连接显示器、退出；右键托盘图标可 显示/隐藏浮条、固定展开、切换吸附边、居中、移到鼠标所在屏幕、重新连接、退出；托盘单击可切换显示。`Alt+F4` 时若托盘可用会隐藏到托盘，从托盘菜单退出。
- **内置岛仔桥接**：与完整版一样，Edge 启动时也会启动 `127.0.0.1:39779` 的桥接服务，所以只开浮条也能让岛仔插件工作。启动参数同样支持 `--no-bridge` 与 `--version`。
- 与完整版二选一使用即可（两者都会尝试占用桥接端口，后启动的会自动复用已有桥接；同一时间建议只开一个界面访问 DDC）。环境变量 `P2425D_NO_TRAY=1` 可关闭托盘用于测试。
- 可执行文件：`dist\P2425D Edge.exe`（约 48 MB），构建配置 `P2425D_Edge.spec`，入口 `edge_main.py`，核心实现 `p2425d/ui/edge_window.py`。

### 为什么有些 OSD 项目不能控制

对 P2425D 做了能力字符串核对与 VCP 逐项探测，以下项目**没有可用的 DDC/CI 寄存器**，因此应用不提供假控件，只提示用显示器背后的摇杆调整：

- 宽高比（16:9 / 4:3 / 5:4）
- 响应时间（Normal / Fast）
- 输入色彩格式（RGB / YCbCr）
- Auto Select 等输入自动切换选项

另外 `0x62`（音量）和 `0x8D`（静音）虽然探测时能读回数字，但 P2425D 的能力字符串并未声明它们，且机器没有扬声器，所以本应用不展示。

---

## 三、P2425D 真机校验记录

测试环境：DELL P2425D（HDMI，2560 × 1440 @ 100 Hz），Windows 10 x64，NVIDIA 驱动。项目内附的两个真机脚本会修改参数并在结束时恢复原值：

| 项目 | 实测结果 |
| --- | --- |
| 能力字符串 | `vcp(02 04 05 08 10 12 14(05 08 0B 0C) 16 18 1A 52 60(0F 11) 63() 87 AA(...) AC AE B2 B6 C8 C9 CA CC(02 0A 03 04 0E 09 0D 06) D6(01 04 05) DC(00 03 05) DF E0(03) E2(00 02 04 0E 12 14) F1 F2 FD)` |
| 亮度 `0x10` | 0–100，可写，回读一致 |
| 对比度 `0x12` | 请求 0/10/24 都回读 25；26→26、30→30，**DDC 下限 25** |
| 锐度 `0x87` | 51–54→50、55–59→60、5→10，**按 10 吸附** |
| RGB 增益 `0x16/0x18/0x1A` | 请求 0/10/29 都回读 30，**下限 30**；写入后读 `0xE2` 变为 `0x14`（自定义） |
| 色彩预设 | 写 `0xDC`(标准/电影/游戏) 或 `0x14`(暖色/冷色/自定义)，读 `0xE2` 分别得到 `0x00/0x02/0x04/0x0E/0x12/0x14` |
| 输入源 `0x60` | 当前 HDMI 读作 `0x1111`（16 位字），按低字节解码为 `0x11`；`0x0F` 为 DisplayPort |
| OSD 语言 `0xCC` | 当前 `0x0D` 简体中文；能力声明 8 种语言 |
| `0x62` / `0x8D` | 能读回 100 / 1，但**未在能力字符串中声明**，不暴露 |
| `CAPABILITIES` 请求 | 在测试机上单次耗时约 **1.8 秒**，因此桌面端与桥接对 P2425D 直接使用实测能力表，避免启动慢和 2 秒回环读超时 |
| 自动同步 | 每 5 秒快速回读；用户拖动滑块、弹窗打开或正在写入时暂停 |

---

## 四、目录结构

```
P2425D-Control/
├─ main.py / edge_main.py / bridge_main.py   完整版 / 桌面浮条 / 独立桥接入口
├─ P2425D_Control.spec               完整图形版 PyInstaller 配置
├─ P2425D_Edge.spec                  桌面浮条版 PyInstaller 配置
├─ P2425D_Bridge.spec                桥接版 PyInstaller 配置（无 Qt 依赖）
├─ requirements.txt
├─ run_gui.bat / run_edge.bat / run_bridge.bat / build.bat
├─ p2425d/
│  ├─ ddc.py                         dxva2 封装（枚举、VCP 读写、时序）
│  ├─ capabilities.py                能力字符串解析、P2425D 语义表、范围与诊断
│  ├─ scenes.py                      内置场景与自定义场景
│  ├─ controller.py                  串行 DDC 后台控制器（Qt 信号）
│  ├─ bridge.py                      岛仔本机回环桥接（HTTP 服务 + 严格动作白名单）
│  ├─ edge.py                        桌面浮条入口
│  ├─ store.py                       本机 JSON 设置
│  └─ ui/                            PySide6 界面（完整版页面 + edge_window.py 浮条）
├─ daozai-plugin/                    ★ 岛仔插件包源文件
│  ├─ plugin.json
│  ├─ main.js
│  ├─ cover.png
│  ├─ README.md
│  └─ fixtures/                      在线/边界/离线输入与 Node 动作测试
├─ assets/
│  ├─ app.ico / app.png              应用图标
│  └─ screenshots/                   README 与插件画布截图
├─ dist/
│  ├─ P2425D Control.exe             完整图形版（约 48 MB，含内置桥接）
│  ├─ P2425D Edge.exe                桌面浮条版（约 48 MB，含内置桥接）
│  ├─ P2425D Bridge.exe              独立桥接（约 9.7 MB）
│  ├─ p2425d.display-control-1.1.0.zip   由岛仔 v0.6.81 `--plugin-pack` 打出的插件包
│  └─ test-market/                   岛仔本地测试集市（catalog.json + 插件 ZIP）
├─ tests/test_core.py                纯逻辑单元测试（无硬件依赖）
└─ tools/                            校验、截图、图标/封面生成、桥接自测等脚本
```

---

## 五、桥接 HTTP 接口

只监听 `127.0.0.1:39779`，响应均为 UTF-8 JSON；POST 请求体上限 16 KiB。

### `GET /p2425d/status`

```json
{
  "ok": true,
  "monitor": "DELL P2425D",
  "model": "P2425D",
  "brightness": 59,
  "contrast": 59,
  "sharpness": 50,
  "gains": [100, 100, 100],
  "preset": "standard",
  "preset_label": "标准",
  "input": "HDMI",
  "input_code": 17,
  "inputs": [{"code": 15, "label": "DisplayPort"}, {"code": 17, "label": "HDMI"}],
  "presets": [{"id": "standard", "label": "标准"}],
  "scenes": [{"id": "office", "label": "日间办公"}],
  "limits": {"brightness_min": 0, "contrast_min": 25, "contrast_max": 100, "gain_min": 30, "sharpness_step": 10, "sharpness_max": 100},
  "updated_at": 1797316800,
  "bridge_version": "1.0.0"
}
```

显示器无响应时返回 `{"ok": false, "error": "显示器没有响应 DDC/CI 指令…", ...}`（HTTP 仍为 200，方便插件画出排查步骤）。短时间内的连续读取复用 0.4 秒缓存；每次未命中缓存的读取在真机上约 0.5 秒，动作后直接更新快照缓存，不额外整轮回读。

### `POST /p2425d/action`

| 请求体 | 作用 |
| --- | --- |
| `{"action":"brightness","delta":5}` | 亮度步进（±5，或 `value` 0–100） |
| `{"action":"contrast","delta":-5}` | 对比度步进（±5，或 `value`，自动钳制到 ≥25） |
| `{"action":"sharpness","delta":10}` | 锐度步进（±10，或 `value`，自动按 10 吸附到 0–100） |
| `{"action":"preset","id":"warm"}` | 切换预设；已在该预设时直接返回「已经是…」 |
| `{"action":"scene","id":"office"}` | 应用内置场景（`office` / `reading` / `cinema` / `night`） |
| `{"action":"input","code":15}` | 切换输入源（`15`=DisplayPort，`17`=HDMI）；目标无信号导致 DDC 断链时返回已发送并保留接口更新 |
| `{"action":"refresh"}` | 只刷新并返回快照 |

响应：`{"ok": true|false, "message": "…", "snapshot": {…与 status 相同结构…}}`。  
拒绝未知动作、越界步进、非整数参数、未知预设/场景；JSON 不合法或不是对象时返回 HTTP 400。

---

## 六、开发与测试

```bat
python -m pip install -r requirements.txt

:: 核心逻辑单元测试（11 项，不需要硬件）
python -m unittest discover -s tests -v

:: 真机桥接自测：读取、步进、预设、场景、拒绝非法动作，最后恢复原值
python tools\bridge_selftest.py

:: 真机界面自动化（完整版）：真实点击滑块/预设/场景/语言/重新扫描，保存并恢复参数，输出截图
python tools\ui_interaction_test.py

:: 真机浮条自动化：悬停停留展开/快速划过不展开/移开收起、固定、滑条/预设/场景点击（日间办公 59/59/50/标准）、展开面板显示器接口胶囊与收起胶囊接口快捷按钮（含悬停不展开、确认弹窗、切换动作使用桩避免切到无信号接口）、系统颜色滤镜真实开关并恢复、四个吸附边定位、拖动移动与自动吸附、菜单项，保存并恢复参数
python tools\edge_interaction_test.py

:: 生成截图（完整版六个页面 / 桌面浮条与吸附边）
python tools\ui_capture.py
python tools\edge_capture.py

:: 插件离线测试（Node，无第三方依赖）
node daozai-plugin\fixtures\test_actions.cjs

:: 用岛仔自己的 CLI 校验清单与 refresh 输出（v0.6.81 测试通过）
daozai.exe --plugin-test daozai-plugin\plugin.json --input daozai-plugin\fixtures\online.json

:: 打包插件 ZIP
daozai.exe --plugin-pack daozai-plugin\plugin.json dist\p2425d.display-control-1.1.0.zip

:: 重新生成 Windows 可执行文件（或直接运行 build.bat）
python -m PyInstaller --clean --noconfirm P2425D_Bridge.spec
python -m PyInstaller --clean --noconfirm P2425D_Control.spec
python -m PyInstaller --clean --noconfirm P2425D_Edge.spec
```

> 说明：岛仔是 GUI 子系统程序，其 `--plugin-test` 通过 `AttachConsole(ATTACH_PARENT_PROCESS)` 向父控制台输出；在 IDE 或重定向管道里直接运行时可能看不到文字，用 Python `subprocess.run(..., capture_output=True)` 调用即可拿到完整结果。

插件脚本本身已用 Node 的 `vm` 模块覆盖：正常/边界/离线/显示器未响应/桥接异常/未授权 refresh、17 个画布热区与动作请求体、接口切换二次确认（输入源步骤不提前 POST）、本机应用离线一键启动、常驻画布主点击、回执更新、逻辑失败、传输错误、未知动作、输出体积（约 9.2 KB < 64 KiB）与节点约束。

---

## 七、排查

| 现象 | 处理 |
| --- | --- |
| 岛仔里提示数据源未授权 / 等待授权 | 确认桥接已启动（浏览器打开 `http://127.0.0.1:39779/` 应看到服务 JSON），然后在插件授权页重新确认回环地址与 POST 路径 |
| 插件页显示「显示桥接未连接」 | 运行 `P2425D Control.exe`、`P2425D Edge.exe` 或 `P2425D Bridge.exe`；或把 EXE 拖入插件页后在离线画布点「启动 …」；保持后台运行 |
| 浮条找不到 / 被隐藏 | 右键系统托盘里的 P2425D 图标选「显示浮条」；或重新运行 `P2425D Edge.exe`；浮条被固定在另一块屏幕时可用托盘菜单「移到鼠标所在屏幕」 |
| 插件页/控制中心提示 DDC/CI 无响应 | 显示器需开机；OSD → 其他 → DDC/CI 设为开启；尽量直连 HDMI/DP，不经扩展坞/KVM/转接器 |
| 页面能读但点击后没有变化 | 检查是否达到岛仔每分钟 10 次 POST 限制；看底部状态行或岛仔开发者工具日志 |
| 切换输入源后控制中心显示无响应 | 换到另一路输入后，本机所在输入的 DDC 通道会消失；用显示器摇杆切回原输入，然后点击右上角刷新（F5） |
| `P2425D Bridge.exe` 启动即退出 | 可能已有桥接（包括桌面控制中心）占用了 `39779` 端口；`netstat -ano | findstr :39779` 查看 |
| 杀掉进程后按钮仍未恢复 | 显示器的 DDC 写入需要约 0.2 秒稳定；重新点击刷新或重开插件页 |

---

## 八、参考与致谢

- Dell Pro 24 Plus QHD Monitor P2425D User's Guide（OSD 菜单、输入、预设模式、语言列表）
- [Renly1994/xiaotang-daozai](https://github.com/Renly1994/xiaotang-daozai)：插件 SDK v1 设计、schema、回环动作代理与宿主 v0.6.81
- [rockowitz/ddcutil wiki: Dell](https://github.com/rockowitz/ddcutil/wiki/Dell) 与社区公开的 Dell MCCS 笔记（部分 VCP 语义）
- 硬件行为笔记中关于 P2425D 对比度/增益下限与锐度步进的公开记录，以及本机对这些行为的逐项复测

本项目为独立第三方工具，与 Dell Technologies 或岛仔作者没有官方关联；Dell、P2425D 与 Daozai/岛仔 是其各自权利人的商标或名称。

---

## 九、许可

本项目以 [MIT License](LICENSE) 开源。
