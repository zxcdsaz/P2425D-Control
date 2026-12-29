# P2425D 显示控制 · 岛仔插件

为 [岛仔 Daozai](https://github.com/Renly1994/xiaotang-daozai) 写的 Dell P2425D 显示器控制插件。它把显示器参数做成岛仔里的一个独立状态页，并在收起的小岛上提供可点击的常驻亮度读数；桥接未运行时，还能用已授权的本机应用从插件页一键启动。

- 插件 ID：`p2425d.display-control`
- 版本：`1.1.0`
- 类型：`runtime: "js"`，`owner: "status"`，API v1
- 能力：`status.page`、`status.canvas`、`action`、`timer`、`island.pinned`、`apps.launch`
- 权限：`source.read: "loopback"`、`source.write: "loopback"`（本机回环读取 + 点击动作代理）
- 刷新：可见时 5 秒（由宿主按本机回环规则放宽；后台至少 60 秒）
- 已在岛仔 **v0.6.81** 正式版用宿主自带的 `--plugin-test` 校验通过（在线、边界、离线三组夹具）；此前的 v0.6.77 也兼容基础功能

## 为什么需要本机桥接

岛仔插件运行在 QuickJS 沙箱里，不能直接调用 Win32 / dxva2，也不能直接读写 DDC/CI。SDK v1 为 Windows 状态页提供了官方的「回环数据源 + 本机动作代理」：

```
岛仔插件（main.js）
   │  GET  /p2425d/status   ← 宿主按 refreshSeconds 读取，注入 input.source.text
   │  POST /p2425d/action   ← 只有用户点击画布热区后，宿主才提交一个 JSON 对象
   ▼
P2425D Bridge（127.0.0.1:39779）
   ▼
dxva2.dll → DDC/CI → Dell P2425D
```

桥接由同仓库的 Python 程序提供，三种运行方式任选其一：

| 方式 | 文件 | 说明 |
| --- | --- | --- |
| 桌面控制中心 | `dist/P2425D Control.exe` | 关闭窗口会最小化到托盘，桥接继续运行 |
| 桌面浮条（Edge 版） | `dist/P2425D Edge.exe` | 吸附屏幕边缘的极简浮条，同样内置桥接；悬停展开、移开收回 |
| 独立桥接 | `dist/P2425D Bridge.exe` | 只有本机 HTTP 服务，无图形界面，适合只装插件的人 |

桥接只监听 `127.0.0.1:39779`，动作白名单固定为亮度、对比度、锐度步进、六个色彩预设、四个内置场景和输入源切换（`0x60`），不提供任意命令或文件访问。同一时间只允许一个桥接实例（Windows 下使用独占端口绑定）。

## 安装

1. **启动桥接**（任选其一；也可以跳过这一步，完成第 4 步后从插件页一键启动）：
   - 运行 `P2425D Control.exe`、`P2425D Edge.exe` 或 `P2425D Bridge.exe`。  
   - 桥接也可以放在「启动」文件夹里随 Windows 登录启动；Control / Edge 启动时都会自动启动它（`--no-bridge` 可关闭）。
2. **安装插件**（任选一种）：
   - **本地插件**：岛仔 → 设置 → 插件 → 已安装 → 开发者工具 → **安装本地插件…**，选择本目录的 `plugin.json`。
   - **本地测试集市**：同一位置点 **导入测试集市目录…**，选择 `dist/test-market/catalog.json`，然后到插件集市切到「本地测试」，在「P2425D 显示控制」上点安装。
3. **启用插件**：在「已安装」打开「P2425D 显示控制」的开关。
4. **授权本机数据源**：在「已安装」里找到本插件，打开它的 **授权数据源 / 本机接口**：
   - 读取地址已由清单预填：`http://127.0.0.1:39779/p2425d/status`
   - 确认界面列出的写入路径：`POST /p2425d/action`
   - 不需要配对凭据（清单未声明 `loopbackBearer`）。
5. **可选：添加本机应用**（离线一键启动）：
   - 把 `P2425D Edge.exe` 或 `P2425D Bridge.exe`（或指向它们的无参数快捷方式）**拖到展开的插件页**；旧版宿主可在插件设置页的「本机应用」添加。
   - 之后桥接未运行时，离线画布会出现「启动 …」按钮；点击由岛仔启动该应用，几秒后自动刷新连接。
   - 插件优先选择名称含 `P2425D` 且带 `Bridge` 的应用，其次 `Edge`、`Control`，不会启动无关应用。
6. **打开页面**：在岛仔的页面管理或侧栏打开「P2425D 显示控制」。如页面没有出现，到 设置 → 页面管理 → 状态详情 确认它已启用。  
   在插件设置页（设置 → 页面管理 → 状态详情 → P2425D 显示控制）可开启「在岛上常驻显示」，收起时显示 `☀ 亮度 59% · 标准`。在支持常驻主点击的岛仔中，点击这个小胶囊会直接打开插件页。

> 首次启用、修改权限或更新插件后，如果页面提示未授权或离线，请重新确认上面的数据源授权，并确认 `http://127.0.0.1:39779/p2425d/status` 能返回 JSON。也可以在浏览器直接打开该地址确认桥接是否在运行。

## 页面能做什么

| 操作 | 触发 | 下发到桥接的 JSON | 说明 |
| --- | --- | --- | --- |
| 亮度 − / + | 亮度行的两个按钮 | `{"action":"brightness","delta":±5}` | 0–100%，到达边界后按钮变灰，不在画布生成热区 |
| 对比度 − / + | 对比度行 | `{"action":"contrast","delta":±5}` | P2425D 的 DDC 下限是 25；到下限后保持 25 并提示 |
| 锐度 − / + | 锐度行 | `{"action":"sharpness","delta":±10}` | 与面板一致，按 10 步进（0–100） |
| 色彩预设 | 六个预设按钮 | `{"action":"preset","id":"standard"}` 等 | `standard` / `movie` / `game` / `warm` / `cool` / `custom`；合并 `0xDC` 与 `0x14`，用只读 `0xE2` 确认 |
| 一键场景 | 四个场景按钮 | `{"action":"scene","id":"office"}` 等 | `office` 日间办公 59/59/50/标准；`reading` 阅读时光 42/50/60/暖色；`cinema` 影音之夜 55/65/50/电影；`night` 深夜护眼 22/45/40/暖色 |
| 显示器接口 | 顶栏并排「DP」「HDMI」（当前接口高亮） | `{"action":"input","code":15\|17}` | `15`=DisplayPort，`17`=HDMI。当前接口用蓝色填充高亮；点击另一个接口**不发 POST**，画布下方出现宿主的原生「确认切换 / 取消」按钮；确认后才写入 `0x60` 并回读 |
| 离线启动桥接 | 离线画布「启动 …」 | 不经过桥接 | 由岛仔启动已授权的本机应用（`launchApp`），随后自动刷新 |

- 每次点击，`action(input)` 先返回 `{request:{key:"action",method:"POST",body}}`，宿主把 JSON 提交到 `/p2425d/action`，再用 `input.action.lastWrite` 回调 `action`，插件立即用回执里的新快照重绘。
- **接口切换是两段确认**：第一次点击只渲染确认状态（`status.actions` 使用宿主原生按钮，`statusLayout` 包含 `actions` 组件），5 秒内的普通刷新会自动收起确认；确认后只产生 1 次 POST。目标接口没有信号时屏幕可能黑屏，需要用显示器背后的摇杆切回。
- 画布高度 360（内容区宽 387），在线状态约 83 个图元、17 个可点击热区（边界状态会自动禁用越界按钮），远低于宿主 1500 图元 / 64 热区 / 64 KiB 输出上限。
- 反馈优先：写入中状态标题显示「正在写入显示器…」或「正在切换到 DisplayPort…」，底部状态行变琥珀色；成功显示桥接返回的消息（如「亮度已调整为 64%」「色彩预设已切换为『暖色』」「已切换到 DisplayPort」）；失败显示红色状态与原因。
- 常驻小画布宽 130、高 22：亮度小太阳、当前亮度、当前预设。仅在拿到有效快照时返回 `pinned`；新版岛仔还会得到 `primary: {view:"status"}`，点击直接进入插件页。

## 错误分类与离线引导

| 场景 | 标题 | 画布行为 |
| --- | --- | --- |
| 尚未授权数据源 | 等待授权本机数据源 | 显示数据源授权步骤 |
| 桥接未运行（GET 失败/离线） | 显示桥接未连接 | 显示启动步骤；若有已授权的 P2425D 应用，显示「启动 P2425D Bridge / Edge」按钮；否则提示可把 EXE 拖到本页 |
| 桥接在线但显示器无响应（`ok:false`） | 显示器未响应 | 显示显示器/DDC/CI/连线排查步骤，不提供启动桥接按钮 |
| 桥接返回非法 JSON | 桥接返回异常 | 提示更新/重启桥接，排查 39779 端口 |
| 点击启动本机应用后 | 正在启动桥接… | 提示等待几秒自动刷新 |
| 动作没有回执 | 写入没有送达 | 显示动作错误和桥接排查步骤 |

## 宿主限制

- **写入频率**：岛仔对每个插件的本机动作限流为 **每分钟 10 次 POST**。`− / +` 一次点击就是一次写入，请按需点按；这是宿主的安全限制，桥接不绕过它。预设/场景若已在目标状态会直接返回「已经是…」而不必写 DDC，但宿主仍计一次 POST；接口切换第一次点击不 POST，只有确认切换才计一次。
- **刷新频率**：本插件满足「`owner:status` + `timer` + `source.read:loopback`」，所以 `refreshSeconds: 5` 在页面可见或常驻显示时生效；两处都不可见、锁屏或后台时宿主会自动降到至少 60 秒。
- **离线/未授权**：桥接未启动时宿主会直接显示数据源离线，不会运行脚本；桥接在线但显示器无响应时，脚本会收到 `{"ok":false,"error":"…"}` 并画出显示器排查步骤；尚未授权时脚本返回「等待授权本机数据源」的占位画布。
- **不暴露的写操作**：待机/关机、恢复出厂设置、OSD 语言都不在插件动作白名单内；如果未来需要，请只在桌面控制中心里操作。
- **本机应用授权**：由岛仔管理路径与快捷方式，插件只能拿到 `{id,name,image}` 并通过 `launchApp` 启动已授权应用；最多 24 个（旧版 8 个）。

## 清单要点

```json
{
  "id": "p2425d.display-control",
  "version": "1.1.0",
  "owner": "status",
  "capabilities": ["status.page", "status.canvas", "action", "timer", "island.pinned", "apps.launch"],
  "permissions": {"source.read": "loopback", "source.write": "loopback"},
  "loopbackDefaultUrl": "http://127.0.0.1:39779/p2425d/status",
  "writeSources": [{"key": "action", "path": "/p2425d/action"}],
  "refreshSeconds": 5,
  "statusLayout": {"components": [{"type": "canvas"}, {"type": "actions"}], "style": {"accent": "#4DA3FF", "surface": "card"}}
}
```

`cover.png` 为 960×540 PNG，约 200 KiB（上限 256 KiB）。

## 文件

```
plugin.json                 清单
main.js                     插件脚本（refresh / action）
cover.png                   插件封面
README.md                   本文件
fixtures/online.json        典型状态输入（真实桥接快照的样例，含 inputs/input_code）
fixtures/boundaries.json    边界状态（亮度 100、对比度 25、锐度 100、自定义）
fixtures/offline.json       桥接在线但显示器无响应
fixtures/make_fixtures.py   重新生成夹具
fixtures/test_actions.cjs   Node 离线测试：refresh / action / 回执 / 离线分类 / 接口确认 / 本机应用启动 / 常驻主点击 / 边界
```

## 开发与验证

```bat
:: 1) 宿主真实校验（需要岛仔 v0.6.81 的 daozai.exe；结果走 AttachConsole，建议用 Python subprocess 捕获）
daozai.exe --plugin-test plugin.json --input fixtures\online.json
daozai.exe --plugin-test plugin.json --input fixtures\boundaries.json
daozai.exe --plugin-test plugin.json --input fixtures\offline.json

:: 2) 打包与提交到本地测试集市
daozai.exe --plugin-pack plugin.json ..\dist\p2425d.display-control-1.1.0.zip
daozai.exe --plugin-submit ..\dist\p2425d.display-control-1.1.0.zip test-market\catalog.json

:: 3) 不依赖宿主的动作/回执测试
node fixtures\test_actions.cjs

:: 4) 画布预览（近似渲染成 PNG，便于检查排版）
python ..\tools\preview_plugin_canvas.py <输出 JSON 目录> <PNG 目录>
```

开发时在岛仔「设置 → 插件 → 开发者工具」打开「监视文件变化」，修改 `main.js` 保存后会自动重载并保留数据。修改后重新安装可先在「已安装」卸载并选择保留数据，再重新选择 `plugin.json`。

## 设计取舍

- **不用通用滑条**：宿主画布热区只响应点击，不支持拖拽；所以采用 `− / +` 步进按钮，并配合清晰的进度条、数值回滚动画（`animate: spring`）和边界禁用态。
- **读回值为准**：插件从不自行推断写入后的数字，总是使用桥接 POST 回执中的 `snapshot` 重绘；下一次 GET 会再次核对。
- **接口切换要确认**：切换输入源有黑屏风险，因此画布并排显示「DP」「HDMI」两个接口胶囊（当前接口高亮），点击另一个接口只触发本地确认态，确认按钮使用宿主原生 `status.actions`；确认后桥接也只接受白名单内的 `code`。
- **优先用宿主的原生能力**：离线启动用 `apps.launch`、确认按钮用 `status.actions`、常驻胶囊主点击用 `primary`，不自己做弹窗或进程管理；缺少新能力的旧宿主会走兼容分支。
- **主题自适应**：中性色全部使用 `$card` / `$track` / `$text` / `$muted` 主题令牌，在经典黑、奶油、毛玻璃等皮肤下都保持可读；只有类别色（亮度琥珀、对比度蓝、锐度青、预设色）使用固定颜色。
- **安全边界**：动作请求体只由插件根据固定按钮生成，桥接再按白名单校验；只监听本机回环地址，不监听 `0.0.0.0`。

## 许可与致谢

插件脚本、封面与示例由本项目原创。岛仔插件 SDK 的字段与限制参考 [Renly1994/xiaotang-daozai](https://github.com/Renly1994/xiaotang-daozai) 的 `docs/plugins/sdk-v1-design.md`、`sdk-v1.schema.json` 与宿主源码；P2425D 的参数语义来自 Dell Pro 24 Plus QHD Monitor P2425D User's Guide 与真机实测。
