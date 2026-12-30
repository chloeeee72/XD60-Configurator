# XD60 固件源码（base.hex 的来源）

`firmware-source/` 里是生成配置器内置 `base.hex` 所用的 QMK keymap 与依赖：

| 文件 | 说明 |
| --- | --- |
| `keymap.c` | 6 层 Classic 键位 + QMK 动态键位表接入 + raw HID 扩展（实时写入 / 层级上报 / 按键测试矩阵事件 / 键位表回读 / 灯光配置） |
| `config.h` | `DYNAMIC_KEYMAP_LAYER_COUNT 6`（ATmega32U4 EEPROM 容量上限：6 层 840B + 配置区 36B + 宏区 148B ≈ 1024B） |
| `effects.h` / `frame.h` | XD60 原 Classic 单色背光灯效（Timer1 驱动），在 `keyboard_post_init_user` 末尾调用 `xd60_dk_init()` 初始化动态键位表；`effects.h` 末尾新增 `xd60_light_get()` / `xd60_light_set()` 供 raw HID 读取/设置灯光配置；需要 `BACKLIGHT_DRIVER = custom` |
| `rules.mk` | `BACKLIGHT_ENABLE = yes`、`BACKLIGHT_DRIVER = custom`、`RAW_ENABLE = yes`、`DYNAMIC_KEYMAP_ENABLE = yes` |
| `LICENSE-LUFA.txt` | 键盘固件用到的 LUFA 库许可 |

## 动态键位表（类 VIA 实时改键）

- 启用 QMK 内置 `DYNAMIC_KEYMAP_ENABLE`（不启用 `VIA_ENABLE`，raw HID 处理仍由本 keymap 的 `raw_hid_receive` 实现）。
- QMK 把 6 层 × 5 行 × 14 列 × 2 字节 = **840 字节**键位表存在 EEPROM 的 `EECONFIG_SIZE`（36）之后，宏缓冲区 148 字节在后，总计 1024 字节。
- `keymaps[8]` 只保留 6 层（QMK 静态断言要求 flash 层数 ≤ 动态层数），作为首次初始化 / `dynamic_keymap_reset()` 的默认键位。
- `xd60_dk_init()` 在启动时检查 EECONFIG 的 `keyboard` 字段（`eeconfig_read_kb()`）是否等于 `0x58444B31`：
  - 不等于（首次刷入本固件，或 EEPROM 被擦除）：调用 `dynamic_keymap_reset()` 用 flash 的 `keymaps` 填充 EEPROM，并写入标记；
  - 等于：保留 EEPROM 中已有的实时键位，不动用户改动。
  标记放在 `keyboard` 字段，不影响 `effects.h` 存在 `user` 字段里的灯效设置。
- 改一个键：`dynamic_keymap_set_keycode(layer, row, col, kc)` 调用 `eeprom_update_byte` 写 2 字节（约 7ms），键位查找经 `keymap_key_to_keycode → keycode_at_keymap_location → nvm_dynamic_keymap_read_keycode` 立即生效，无需重启。

## 复现编译

环境：QMK Firmware `8c04f471`（2025 年末版本）、`avr-gcc 16.1.0`、Python 3 + QMK CLI（`qmk`）。

1. 准备 QMK 源码树（`qmk_firmware/`，对应 `xiudi/xd60/rev2`）。
2. 把本目录文件复制到 `keyboards/xiudi/xd60/keymaps/classic/`：
   `keymap.c`、`config.h`、`effects.h`、`frame.h`、`rules.mk`。
3. 编译：

   ```bash
   make xiudi/xd60/rev2:classic
   ```

   得到 `xiudi_xd60_rev2_classic.hex`，即本项目的 `base.hex`
   （SHA-256：`5974562bdffac962a595ff371cfe803df87097cf717e39b28d1dcc366668d4b5`，22170 / 28672 字节）。

   > 在 Git Bash 等命令行长度受限（约 8 KB 的 msys sh）的环境里，如果报 `obj.txt` 的
   > `unexpected EOF`，可加 `INTERMEDIATE_OUTPUT=q`（或更短的构建目录）缩短命令行。

> 说明：`keymaps` 符号位于 `0xAC`、大小 840 字节（6 层 × 5 行 × 14 列 × 2 字节）。
> 配置器烧录时只替换 `base.hex` 里的这段键位表（默认键位），其余程序字节保持 `base.hex` 原样；
> 因此删改 `keymap.c` 里的代码后要同步更新配置器的 `base.hex`，若 `keymaps` 地址变化还需更新
> `xd60_configurator.pyw` 的 `KEYMAP_OFFSET`。

## raw HID 协议摘要（报告长度 32 字节，Windows 读取时可能带 1 字节报告 ID `00`）

| 方向 | 报文 | 说明 |
| --- | --- | --- |
| 键盘 → 电脑 | `58 D6 01 <层号> <layer_state 4B>` | 切层时主动上报 / 查询回复 |
| 电脑 → 键盘 | `58 D6 02` | 查询当前层 |
| 电脑 → 键盘 | `58 D6 03` | 查询固件能力 |
| 键盘 → 电脑 | `58 D6 04 <proto=1> <layers=6> <rows=5> <cols=14> <flags=0x03>` | `flags bit0 = 支持 EEPROM 动态键位表实时写入`，`bit1 = 支持灯光配置` |
| 电脑 → 键盘 | `58 D6 05 <off_lo> <off_hi>` | 从 EEPROM 动态键位表读 24 字节 |
| 键盘 → 电脑 | `58 D6 06 <off_lo> <off_hi> <total_lo> <total_hi> <24B 数据>` | 分块回复；`total = 840` |
| 电脑 → 键盘 | `58 D6 0A <layer> <row> <col> <kc_lo> <kc_hi>` | 实时写入单个键位到 EEPROM |
| 键盘 → 电脑 | `58 D6 0A <ok>` | `1` 成功 / `0` 参数错误（层/行/列越界） |
| 电脑 → 键盘 | `58 D6 08` | 取出按键测试事件队列（最多 28 个事件） |
| 键盘 → 电脑 | `58 D6 07 <count> <event…>` | `event = ((row*14 + col) << 1) | 按下?1:0` |
| 电脑 → 键盘 | `58 D6 09` | 清空按键测试事件队列 |
| 电脑 → 键盘 | `58 D6 0B` | 查询当前灯光配置 |
| 键盘 → 电脑 | `58 D6 0C <enabled> <level> <group> <mode> <reaction> <tempo>` | 灯光状态（见下） |
| 电脑 → 键盘 | `58 D6 0D <enabled> <level> <group> <mode> <reaction> <tempo>` | 设置灯光配置并写 EEPROM（立即生效） |
| 键盘 → 电脑 | `58 D6 0D <ok>` | `1` 成功 / `0` 参数错误 |

按键事件在 `matrix_scan_user` 中由相邻两次矩阵扫描结果比较得到，与键码 / 当前层无关。

## 灯光配置（effects.h 扩展）

- 状态字段：`enabled` 背光开关；`level` 亮度 1–6；`group` 0=自动灯效组 / 1=按键联动组；`mode` 0=常亮 / 1=柔和呼吸 / 2=双心跳 / 3=涟漪；`reaction` 0=轻触即亮 / 1=余辉渐暗 / 2=蓄力叠加 / 3=反相 / 4=空闲呼吸 / 5=单次强调；`tempo` 0=中(50ms) / 1=快(38ms) / 2=慢(75ms)。
- `xd60_light_set()` 会同步更新 `reactive/reaction/mode/tempo`，处理背光开关与亮度（`backlight_disable()` / `backlight_level()`），并把配置写入 EECONFIG 的 `user` 字段（`SETTINGS_TAG 0x584B0000` 位域：bit0-3 模式、bit4-7 速度、bit8-10 联动、bit11 是否联动组），随后 `restart_effect()` 立即应用。启动时 `keyboard_post_init_user()` 读取同一字段恢复上次设置，与 Fn 层 `LIGHT_*` 键共享同一份状态。
