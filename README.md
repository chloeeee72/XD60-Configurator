# XD60 键盘配置器

> 给 **XD60 rev2（ATmega32U4，64/65 键多配列 PCB）** 用的轻量级可视化改键工具，体验类似 **VIA**：点一下键位、按一下新功能键，改动通过 raw HID **实时写入键盘 EEPROM，立即生效、无需刷固件**。支持 9 种配列、6 个层级、独立灯光效果页面、实时层级跟随、按键测试和从键盘读回配置。

<p align="center">
  <img src="docs/main-dark.png" alt="XD60 键盘配置器主界面（深色）" width="860">
</p>

<p align="center">
  <a href="https://github.com/chloeeee72/XD60-Configurator/releases/latest"><img src="https://img.shields.io/badge/下载-XD60--Configurator.exe-2563EB?style=for-the-badge&logo=windows&logoColor=white" alt="下载最新版"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-334155?style=flat-square" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/license-GPL--2.0--or--later-16A34A?style=flat-square" alt="GPL-2.0-or-later">
  <img src="https://img.shields.io/badge/QMK-8c04f471-0F172A?style=flat-square" alt="QMK 8c04f471">
</p>

---

## 目录

- [功能特性](#功能特性)
- [下载与使用](#下载与使用)
- [界面预览](#界面预览)
- [快速上手](#快速上手)
- [层级（最多 6 层）](#层级最多-6-层)
- [灯光效果](#灯光效果)
- [按键测试模式](#按键测试模式)
- [从键盘读回配置](#从键盘读回配置)
- [支持的配列](#支持的配列)
- [固件与 raw HID 协议](#固件与-raw-hid-协议)
- [从源码运行 / 自己打包 exe](#从源码运行--自己打包-exe)
- [目录结构](#目录结构)
- [常见问题](#常见问题)
- [已知限制](#已知限制)
- [许可证与致谢](#许可证与致谢)

## 功能特性

- **可视化改键（非弹窗侧栏）**：点击键盘图上任意键位，右侧栏直接展开「编辑按键」面板（内嵌在主窗口里，不再弹出窗口）；点一下「按下新的功能键」再按真实键盘上的键即可捕获，也可以按分类或跨分类搜索键码列表挑选（支持修饰键、F1–F24、媒体/系统键、鼠标键、小键盘、层级键、Classic 灯光键、透明/空键）。搜索 `mo`、`层`、`end` 都能直接找到。选中只画细描边，未改键就关闭不会留下突兀的常亮块。
- **多配列兼容**：内置 9 种配列预设（65 键当前板、64 键标准、分裂退格、分裂左 Shift、66/67 键组合、61 键 ANSI 标准）。未装配的位置不会写入键位，切换配列不会丢失已配置过的隐藏位置。
- **类 VIA 实时改键（免刷固件）**：改一个键、复制/清空一层、导入配置或恢复默认，都会通过 raw HID 立刻写入键盘的 EEPROM 动态键位表（QMK `DYNAMIC_KEYMAP`），松手即生效、断电记忆。没连键盘时改动会先暂存在本地，重新连上后自动补写；状态行实时显示「✓ 已实时同步到键盘 / ● 有 N 处改动还没写入键盘」。
- **6 个层级**：基础层、Fn 层、第 3–6 层；支持 `MO / TG / TO / OSL / DF` 切层键，右侧编辑面板的「层级入口」一栏选好目标层后点一下按钮即可，不用背键码。（受 ATmega32U4 1 KB EEPROM 限制，6 层是动态键位表上限。）
- **独立灯光效果页面**：顶部导航「灯光效果」在同一个窗口内切换到独立的灯光设置页（不是弹窗）：背光开关、6 档亮度、慢/中/快速度、自动灯效组（常亮/柔和呼吸/双心跳/涟漪）与按键联动组（轻触即亮/余辉渐暗/蓄力叠加/反相/空闲呼吸/单次强调）。点一下设置立即通过 raw HID 写入键盘 EEPROM，实时生效、断电记忆。
- **实时层级同步**：键盘当前处于哪一层，配置器上面对应的层级标签就自动亮起，右上角同步显示当前层；手动编辑其它层时不会被强行切走，只有键盘真正切层时才跟随。
- **烧录前层级入口安全检查**：自动检测「进得去出不来」的层陷阱（例如 `TG(2)` 进入第 3 层后，第 3 层的 Menu 位置被设成 `×` 挡住了退出；或 `TO(n)` 进入后没有返回键），阻止烧录并提供一键修复；对「设了键位但没有任何键能进入」的层给出提示。
- **同步状态提示**：每次实时写入或烧录成功后保存键盘键位快照；之后改键若没连键盘 / 写入失败，状态行变黄提示「● 有 N 处改动还没写入键盘」，同步后变绿「✓ 已实时同步到键盘」。若键盘里还是旧固件，会提示「键盘固件较旧：烧录一次固件后即可实时改键」。
- **按键测试模式**：测过的键保持常亮，并按点击次数逐级加深（1 级最浅 → 6 级最深，角标显示 `×N`），没测过的键保持初始样式；按下的瞬间显示矩阵坐标 `[行,列]` 与「第 N 次」。测试期间会拦截系统键盘输入并关闭本窗口输入法，不会弹出中文输入法或误输入；右侧卡片显示已测试进度并可「重置标记」（需要新固件）。
- **从键盘读回配置**：把键盘 EEPROM 里 6 层键位表（840 字节）读回来并自动识别配列；第一次在全新电脑上连接时也会自动读取键盘配置（以键盘为准）。
- **一键烧录固件（仅升级/修复时需要）**：内置 `dfu-programmer`，自动完成擦除 → 写入 → 整片回读校验 → 启动；烧录时显示等待 DFU 提示框并支持取消，不需要另外安装 QMK Toolbox。
- **细节体验**：可折叠「怎么用」卡片、自定义层级名称（最多 12 字）、自动保存配置（含灯光设置）、导出/导入配置 JSON、恢复默认、窗口位置大小、所在层与所在页面记忆、小屏幕自适应、右侧卡片区和灯光页自动滚动、深色/浅色主题自动跟随 Windows 设置。
- **独立单文件 exe**：内置基础固件、图标和烧录工具，免安装、免 Python 环境，拷贝一个 exe 到别的 Windows 电脑即可使用。

## 下载与使用

### 直接使用（推荐）

1. 到 [Releases](https://github.com/chloeeee72/XD60-Configurator/releases/latest) 下载 **`XD60-Configurator.exe`**（约 11.3 MB，Windows 10/11 x64）。
2. 把它放进任意**可写**目录（例如 `D:\XD60-Configurator\`）后双击运行。首次启动会解包到临时目录，需要 3–5 秒。
3. **首次使用先升级一次固件**：键盘用 USB 接好，点击右下角 **「烧录固件到键盘」**；按提示在键盘上按住 **Fn 再按 Esc**（没反应就用针短按 PCB 背面 Reset 键），程序自动擦除、写入、回读校验并重启键盘。烧完后键盘就支持实时改键了。
4. **以后改键**：点一下键位 → 按下想要的新功能键（或从列表选）→ 点确定即可，改动会**自动写入键盘**，不需要再点任何烧录按钮。

> **配置保存在哪里？** 存在 exe 同目录（`config.json`、`ui_state.json`、`last_flash.json`）；如果 exe 放在不可写目录（如 `Program Files`），会自动改存到 `%APPDATA%\XD60-Configurator`。
>
> **第一次打开提示 Windows 已保护你的电脑？** 这是未签名单文件 exe 的常见 SmartScreen 提示，点「更多信息 → 仍要运行」即可；若杀毒软件误报，可将该 exe 加入信任。
>
> **换到别的电脑首次烧录？** 需要先给 `03EB:2FF4`（ATmega32U4 DFU）安装驱动，可用 [QMK Toolbox](https://qmk.fm/toolbox) 或 [Zadig](https://zadig.akeo.ie/)（WinUSB）安装一次。

### 系统要求

- Windows 10 / 11（x64）
- 键盘：XD60 rev2（ATmega32U4，配列需为 PCB 支持的 LAYOUT_all 多配列）
- 正常使用改键 / 读回 / 按键测试不需要管理员权限；仅首次 DFU 驱动安装可能需要

更详细的中文图文步骤见仓库里的 [`使用说明.txt`](使用说明.txt)。

## 界面预览

| 按键测试模式（常亮 + 点击次数加深） | 内嵌编辑侧栏（非弹窗） |
| --- | --- |
| ![按键测试](docs/test-mode-dark.png) | ![编辑侧栏](docs/key-dialog-dark.png) |
| **浅色主题**（跟随 Windows 日间模式） | 深色主题为页面顶部大图，自动跟随系统切换 |

<p align="center">
  <img src="docs/main-light.png" alt="浅色主题主界面" width="760">
</p>

## 快速上手

1. **选配列和层级**：顶部选择你的 PCB 实际配列（默认「65键 · 当前板（新增键）」，即 64 键 + `'` 与 Enter 之间的新键），点层级标签切换当前编辑层。
2. **改一个键**：点击左边键盘图上的任意键 → 右侧栏直接展开「编辑按键」面板（不弹窗）→ 点「点这里，然后按下你想要的功能键」，再按真实键盘上对应的键；或者从下方列表搜索/选择后点「确定」。选的功能与原来相同时不会写入改动。双击层级标签（或点右侧「改名」）可以给层级起名字，例如把第 3 层改成「影音层」。
3. **设置层级入口**：在编辑面板的「层级入口」栏选目标层，点 `MO 按住 / TG 切换 / TO 直达 / OSL 单次` 即可一步写入（例如把 Menu 键设成 `MO(2)`：选「2 第 3 层」→ 点「MO 按住」）。
4. **自动写入**：点「确定」（或双击列表项）后状态行显示「正在写入键盘…」→ 绿色「✓ 已实时同步到键盘（HH:MM）」，此时改键已经生效，不需要点烧录按钮；未修改就关闭只会提示「未修改」。
5. **验证**：点右上角「按键测试」，逐个按键盘（特别是新焊的键），测过的键会保持常亮并按点击次数加深颜色，右边显示已测试进度。
5.5 **调灯光**：点顶部「灯光效果」切到独立灯光页，点选开关、亮度、速度、自动灯效或按键联动效果即可实时看到键盘背光变化。
6. **升级 / 修复固件**：只有需要更新固件（例如旧固件首次启用实时改键）时才点「烧录固件到键盘」→ 按提示 Fn+Esc 进入 DFU → 等待完成；当前配置会一起写进固件默认键位表，EEPROM 中已有的实时键位会保留。

**右上角「更多 ▾」菜单**：导出配置… / 导入配置… / 从键盘读回配置… / 恢复默认键位…（恢复默认会二次确认）。

**默认键位**：XD60 64 键 Classic 布局，Del/End 已对调（`'` 与 Enter 之间 = Delete，↑ 右侧键 = End），Fn 层保留原来的功能键、媒体键与灯效控制。

### 键盘上的自定义灯效键

固件保留了 XD60 Classic 的 6 档单色背光与灯效控制，Fn 层里原本的灯光组合仍然可用；在配置器列表的「灯光」分类里也可以把 `灯:开关 / 上一种 / 下一种 / 亮度+ / 亮度- / 速度 / 切换组` 绑到任意层、任意键。

## 层级（最多 6 层）

> **为什么是 6 层？** XD60 rev2 的 ATmega32U4 只有 **1 KB EEPROM**。要做到改键即写入，6 层动态键位表需要 `6×5×14×2 = 840` 字节，加上 QMK 配置区 36 字节和宏缓冲区 148 字节，正好用满 1024 字节；7 层需要 980 字节，芯片放不下（VIA 默认通常也只开 4 层）。

| 键 | 行为 | 适合 |
| --- | --- | --- |
| `MO(n)` | 按住时临时进入第 n+1 层，松手立刻回基础层 | Fn 类临时键（最安全） |
| `TG(n)` | 按一下开、再按一下关，手指松开仍保持 | 模式切换，如影音层、小键盘层 |
| `TO(n)` | 按一下直达并独占第 n+1 层（清掉其它层状态） | 完整备用键位；记得在层内放一个 `TO(0)` 返回键 |
| `OSL(n)` | 点一下后下一击临时生效一次第 n+1 层 | 单手临时触发 |
| `DF(n)` | 把默认层改为第 n+1 层 | 较少使用 |

> QMK 层号从 0 开始：`MO(2)` 进入的是界面上标着「2 第 3 层」的那一层。每个层标签可自定义名称（最多 12 字），标签上最多显示 5 个字。

**内置的层入口检查**（烧录前自动运行）：

- 如果某一层能被 `TG / TO / DF` 持久进入，但层内没有任何键能回到基础层（最常见的是 `TG(2)` 的同一位置在本层被设成了空键 `×` 挡住退出），弹窗会阻止烧录并说明原因；能自动修复的（把被挡住的位置恢复为透明 `▽`，或在空闲位置添加 `TO(0)` / `DF(0)`）可以点「自动修复并烧录」。
- 如果某一层设了键位但没有任何键能进入它，只做提示，可选择「仍然烧录」或「返回修改」。
- `MO()` / `OSL()` 这类临时入口不会困住人，不报警。

> 想配置「看视频 / 听歌专用层」？可以把数字行 `1–0`、`-`、`=` 设成 `F1–F12`，`;`、`'` 设成 `Shift+,` / `Shift+.`（B 站等网页播放器倍速），`↑ ↓` 设为音量加减，`← →` 设为上一曲/下一曲；其余字母、空格、回车保持透明，就能边看边打字发评论。

## 灯光效果

点顶部导航 **「灯光效果」** 切换到独立灯光页面（同窗口内页面，不是弹窗）。每个设置点一下就会立即通过 raw HID 写入键盘 EEPROM 并生效，不需要烧录：

<p align="center">
  <img src="docs/lighting-dark.png" alt="灯光效果页面" width="760">
</p>

- **电源与亮度**：背光开关；6 档亮度（1 最暗、6 最亮，点亮度会自动开启）。
- **动画速度**：慢 / 中 / 快，控制呼吸、心跳、涟漪的节奏。
- **自动灯效组**：常亮、柔和呼吸、双心跳、涟漪。
- **按键联动组**：轻触即亮、余辉渐暗、蓄力叠加、反相、空闲呼吸、单次强调。
- 右上角显示实时状态（已同步 / 正在写入 / 有改动未写入 / 固件较旧）；未连接键盘时设置保存在本地，连接后自动写入；旧固件会在页底提示并给出「烧录固件到键盘」按钮。
- Fn 层的 `LIGHT_*` 灯光键仍可临时切换，配置器会同步当前状态。

## 按键测试模式

点右上角 **「按键测试」**（按钮变成蓝色「结束测试」），然后按键盘上的任意键：

- **已测试的键保持常亮**，颜色按点击次数逐级加深（1 次最浅 → 6 次最深），键帽右下角显示次数 **`×N`**；**没测过的键保持初始样式**，一眼区分。
- 按下瞬间该键高亮描边 + 白字，左上角显示矩阵坐标 **`[行,列]`**（例如 `'` 与 Enter 之间的新增键是 `[2,12]`），状态行显示「按下：新键 · 矩阵 [2,12] · 第 N 次」；松开后回到对应次数的常亮色。
- 右侧顶部出现「按键测试」卡片，显示 **已测试 X / Y 键** 进度条和「重置标记」按钮。
- **输入法 / 误输入防护**：测试期间会安装低级键盘钩子拦截所有系统键盘输入，并临时解除本窗口的输入法上下文（IME），因此不会弹出中文输入法候选框、不会把按键输入到别的窗口；请用鼠标点「结束测试」退出（Esc 也会被拦截）。键盘自身的矩阵事件走 raw HID，不受影响。
- 高亮按**物理矩阵位置**显示，与当前层、键码无关，很适合检查焊点、二极管、坏轴或验证烧录后的键位。
- 测试期间配置器不会跟随键盘切层、也不能切换配列；退出后自动同步到键盘实际所在层；键盘被拔掉会自动退出。

> 旧固件不支持该命令时，会提示「按键测试不可用：固件较旧」，点一次「烧录固件到键盘」更新内置固件即可。

## 从键盘读回配置

右上角 **「更多 ▾」→「从键盘读回配置…」**：

- 通过 raw HID 把键盘 EEPROM 里 **6 层键位表（840 字节）** 完整读回，自动识别当前配列并替换当前配置，适合换电脑、配置丢失或误改后恢复。
- 读回后会把本地键盘快照对齐到读到的内容，同步提示变绿「✓ 已与键盘同步」。
- 只读回键位；层级名称保留本地设置。
- **首次连接自动读取**：一台电脑上还没有本地键盘快照时，连接新固件键盘会自动以键盘里的键位为准（类 VIA 行为）。
- 需要键盘以正常模式连接（不能在 DFU 烧录模式），读取时不要按键；键盘里是旧固件时会提示「读取失败」。

## 支持的配列

| 预设 | 说明 |
| --- | --- |
| 65键 · 当前板（新增键） | 默认。64 键 + `'` 与 Enter 之间的新键 |
| 64键 · 标准（无新增键） | 标准 64 键 |
| 65键 · 分裂退格 | 右上角分裂成两个 1u 键 |
| 65键 · 分裂左 Shift | 左 Shift 分裂成两个 1u 键 |
| 66键 · 分裂退格 + 新增键 | |
| 66键 · 分裂退格 + 分裂左Shift | |
| 66键 · 新增键 + 分裂左Shift | |
| 67键 · 全配列 | LAYOUT_all 全部 67 个位置 |
| 61键 · ANSI 标准 | 2.25u 回车、2.75u 右 Shift、8 键底行 |

配列只决定「哪些位置会写入键位」。没有装配的位置在固件里写为空键，配置器会自动跳过。

## 固件与 raw HID 协议

`base.hex` 基于 **QMK Firmware `8c04f471`**（`xiudi/xd60/rev2` 的 Classic 键位，保留单色背光灯效与 Del/End 对调）用 `avr-gcc 16.1.0` 编译，启用 QMK 动态键位表（`DYNAMIC_KEYMAP_ENABLE`，6 层）并在 keymap 里增加了 raw HID 扩展（32 字节报告，usage page `0xFF60`）：

- **动态键位表**：`dynamic_keymap_*` 把 6 层键位存进 ATmega32U4 的 EEPROM（`EECONFIG_SIZE` 36 字节之后，840 字节，宏区 148 字节），键位查找实时读 EEPROM；改一个键约 7 ms 写入并立刻生效。
- **首次初始化**：启动时检查 EECONFIG 的 `keyboard` 字段是否为本固件标记 `0x58444B31`；不存在（首次刷入或 EEPROM 被擦空）就用 flash 中的 `keymaps` 默认表调用 `dynamic_keymap_reset()` 初始化 EEPROM，然后写入标记。标记放在 `keyboard` 字段，不影响 `effects.h` 存在 `user` 字段里的灯效设置。
- **固件升级保留键位**：再次刷写固件不会清掉已有标记；即使 EEPROM 被擦除，flash 默认表也会被配置器写成烧录时的当前配置，键位不会丢。

| 方向 | 报文 | 说明 |
| --- | --- | --- |
| 键盘 → 电脑 | `58 D6 01 <层号> <layer_state 4B>` | 切层时主动上报 / 查询回复 |
| 电脑 → 键盘 | `58 D6 02` | 查询当前层 |
| 电脑 → 键盘 | `58 D6 03` | 查询固件能力（新固件才响应） |
| 键盘 → 电脑 | `58 D6 04 <proto=1> <layers=6> <rows=5> <cols=14> <flags=3>` | `flags bit0 = 支持 EEPROM 实时写入`，`bit1 = 支持灯光配置` |
| 电脑 → 键盘 | `58 D6 05 <off_lo> <off_hi>` | 从 EEPROM 动态键位表读 24 字节 |
| 键盘 → 电脑 | `58 D6 06 <off_lo> <off_hi> <total_lo> <total_hi> <24B 数据>` | 分块回复；`total = 840` |
| 电脑 → 键盘 | `58 D6 0A <layer> <row> <col> <kc_lo> <kc_hi>` | **实时写入单个键位到 EEPROM** |
| 键盘 → 电脑 | `58 D6 0A <ok>` | `1` 成功 / `0` 参数错误 |
| 电脑 → 键盘 | `58 D6 08` | 取出按键测试事件队列（一次最多 28 个） |
| 键盘 → 电脑 | `58 D6 07 <count> <event…>` | `event = ((row*14 + col) << 1) | 按下?1:0` |
| 电脑 → 键盘 | `58 D6 09` | 清空按键测试事件队列 |
| 电脑 → 键盘 | `58 D6 0B` | 查询当前灯光配置 |
| 键盘 → 电脑 | `58 D6 0C <enabled> <level> <group> <mode> <reaction> <tempo>` | 灯光状态：亮度 1–6；group 0=自动灯效 / 1=按键联动；mode 0–3；reaction 0–5；tempo 0=中 / 1=快 / 2=慢 |
| 电脑 → 键盘 | `58 D6 0D <enabled> <level> <group> <mode> <reaction> <tempo>` | **设置灯光配置并写入 EEPROM**（立即生效） |
| 键盘 → 电脑 | `58 D6 0D <ok>` | `1` 成功 / `0` 参数错误 |

- 按键事件在 QMK 的 `matrix_scan_user()` 里比较相邻两次矩阵扫描结果生成。
- 动态键位表在 EEPROM 中按**大端**存放键码（QMK 约定，每个键 2 字节、高字节在前）：`0x06` 报文返回的是原始大端字节，配置器按大端解析；`0x0A` 写入命令里的 `<kc_lo> <kc_hi>` 则是小端数值，由固件转成 EEPROM 大端格式。
- flash 中的 `keymaps` 默认键位表在地址 `0xAC`，共 6 层 × 5 行 × 14 列 × 2 字节 = **840 字节（0x348）**；配置器烧录固件时只替换这一段（写入当前配置），其余程序字节与 `base.hex` 完全一致。
- 灯光配置保存在 EECONFIG 的 `user` 字段（`0x584B0000` 标记 + 开关/亮度/组/模式/联动/速度位域）；亮度与开关同时写入 QMK 背光配置区，固件升级后保留。
- 固件大小 22170 / 28672 字节（约 77.3%），保留原有灯效并新增灯光配置命令。
- 重新编译方法见 [`firmware-source/BUILD.md`](firmware-source/BUILD.md)；`base.hex` 的 SHA-256：`5974562bdffac962a595ff371cfe803df87097cf717e39b28d1dcc366668d4b5`。

## 从源码运行 / 自己打包 exe

```powershell
# 直接运行源码（需要 Python 3.12，自带 tkinter；无需第三方包）
pythonw xd60_configurator.pyw

# 打包单文件 exe（PyInstaller 6.22.3 测试通过）
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name XD60-Configurator --icon icon.ico `
  --add-data "base.hex;." --add-data "icon.ico;." `
  --add-data "tools/dfu-programmer.exe;tools" --add-data "tools/libusb-1.0.dll;tools" `
  xd60_configurator.pyw
```

打包产物在 `dist\XD60-Configurator.exe`。程序也支持无界面导出 HEX：`python xd60_configurator.pyw --export out.hex [config.json]`。

## 目录结构

```
XD60-Configurator/
├── XD60-Configurator.exe      # 独立单文件程序（发布在 Releases 中）
├── xd60_configurator.pyw      # 主程序源码（Python 3 + tkinter，全部界面与逻辑）
├── base.hex                   # 6 层动态键位表基础固件（含 raw HID 实时写入 / 按键测试 / 回读 / 灯光配置）
├── icon.ico                   # 程序图标
├── config.json                # 运行期生成：当前配置（首次运行自动创建）
├── ui_state.json              # 运行期生成：窗口大小位置、上次所在层/页面、卡片折叠状态
├── last_flash.json            # 运行期生成：键盘键位快照（用于判断是否有改动未写入）
├── tools/
│   ├── dfu-programmer.exe     # 内置 DFU 烧录工具
│   ├── libusb-1.0.dll
│   └── licenses/              # dfu-programmer / libusb / 运行库的许可文本
├── firmware-source/           # base.hex 的 QMK 源码（keymap/effects/frame/config.h/rules.mk）与 BUILD.md
├── docs/                      # README 截图
├── 使用说明.txt               # 详细中文使用手册
├── LICENSE                    # GPL-2.0
└── THIRD_PARTY_NOTICES.md     # 第三方组件与许可
```

> `config.json`、`ui_state.json`、`last_flash.json` 属于个人运行数据，不纳入版本库；首次运行会自动生成默认配置。

## 常见问题

**Q：提示「未检测到键盘」？**
检查 USB 线是否接好（尽量用能传数据的线），稍等 2 秒；键盘处于 DFU 烧录模式时不会作为正常键盘显示。

**Q：等待进入烧录模式超时？**
再按一次 Fn+Esc；没反应就用针短按 PCB 背面的 Reset 键，看到键盘停止输入后等 1–2 秒即可。

**Q：回读校验没通过？**
再烧录一次；仍失败请换一根质量可靠的数据线或换 USB 口（避免通过无源 Hub）。

**Q：新键（`'` 与 Enter 之间）没反应或按键测试不亮？**
检查该位置的轴体、焊点和二极管；它的矩阵坐标是 `[2,12]`（行 D2 / 列 D6）。可以用「按键测试」逐颗排查其他键。

**Q：按键测试提示「不可用 / 固件较旧」，或读回配置提示「读取失败」？**
键盘里还是旧固件（没有动态键位表 / 矩阵上报 / 键位回读命令）。点一次配置器右下角「烧录固件到键盘」升级即可；新版 exe 已内置新固件，升级后改键就会自动实时写入。

**Q：读回配置后配列不对？**
程序会按读回矩阵自动推断配列（未装配位置应为空键、底层尽量少空键）；若你恰好把底层多个键设成 `×` 空键导致判断困难，会在当前配列下解析，可手动在顶部下拉框切换成实际配列。

**Q：想完全刷回旧版 2 层 Classic 固件或官方固件？**
可以用 [QMK Toolbox](https://qmk.fm/toolbox) 刷其它 QMK 固件；恢复本配置器默认键位则在「更多 ▾ → 恢复默认键位…」。

**Q：单文件 exe 启动慢？**
PyInstaller 单文件每次启动需要把内置的 Python、Tk 和工具解压到 `%TEMP%`，首次约 3–5 秒，属正常现象；介意可以把源码用 Python 直接运行（约 1 秒内启动）。

**Q：小屏幕上窗口或弹窗太大？**
程序会按屏幕可用区域自动收缩窗口/弹窗（最小 1120×740 起自适应），右侧卡片区在窗口矮时自动出现滚动条。

## 已知限制

- 仅支持 **XD60 rev2（ATmega32U4）** 且使用本项目 `base.hex` 的键盘；不适用于其它 QMK 键盘或原版固件。
- **最多 6 层**：受 ATmega32U4 的 1 KB EEPROM 限制，动态键位表只能放 6 层（见上文说明）。
- 键盘里是旧固件时，改键不会实时写入（状态行会提示「键盘固件较旧」），灯光页也无法实时控制背光；改动只保存在本地，烧录一次固件后恢复实时写入和灯光配置。
- 只支持 Windows 10/11（使用 Win32 API 做 DFU/HID/系统主题检测）。
- 首次烧录需要系统已为 `03EB:2FF4` 安装 DFU 驱动；本机已装，换电脑需先安装一次。
- 烧录时不要拔线或断电；虽然写入后有整片回读校验，但任何刷机操作都存在风险，请确认了解后再使用。
- 配置器只改键位表，不改灯效参数；灯效设置（存在 EECONFIG 的 `user` 字段）与动态键位表互不影响。
- 实时写入使用 EEPROM（ATmega32U4 标称 10 万次擦写/单元，QMK `eeprom_update_byte` 只在值变化时写），正常改键频率完全够用。

## 许可证与致谢

- 本项目以 **GPL-2.0-or-later** 发布，见 [`LICENSE`](LICENSE)；第三方组件与许可见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
- 感谢 [QMK Firmware](https://qmk.fm/)、[LUFA](https://www.lufa-lib.org/)、[dfu-programmer](https://dfu-programmer.github.io/)、[libusb](https://libusb.info/) 与 [PyInstaller](https://pyinstaller.org/)。
- `base.hex` 的固件源码完整提供于 [`firmware-source/`](firmware-source/)。

---

### English overview

A lightweight VIA-style Windows GUI configurator for the **XD60 rev2** (ATmega32U4) mechanical keyboard: click a key on the visual keyboard, press the desired key (or pick from a searchable list), and the change is written to the keyboard's EEPROM over raw HID immediately — no firmware flash needed for keymap edits. Supports 9 layout presets, 6 layers (`MO/TG/TO/OSL/DF`, limited by the 1 KB EEPROM of the ATmega32U4), live layer sync, layer-entry safety checks, live sync status, key test mode (highlights pressed keys with `[row,col]` matrix coordinates), reading the keymap back from the keyboard, dark/light theme following Windows, and a single-file portable exe. Download the latest `XD60-Configurator.exe` from [Releases](https://github.com/chloeeee72/XD60-Configurator/releases/latest). Source, firmware keymap and build instructions are in this repository. Licensed under GPL-2.0-or-later.
