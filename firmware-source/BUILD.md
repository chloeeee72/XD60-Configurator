# XD60 固件源码（base.hex 的来源）

`firmware-source/` 里是生成配置器内置 `base.hex` 所用的 QMK keymap 与依赖：

| 文件 | 说明 |
| --- | --- |
| `keymap.c` | 8 层 Classic 键位 + raw HID 扩展（层级上报 / 按键测试矩阵事件 / 键位表回读） |
| `effects.h` / `frame.h` | XD60 原 Classic 键位的单色背光灯效（Timer1 驱动），需要与 `BACKLIGHT_DRIVER = custom` 配套 |
| `rules.mk` | 该 keymap 的构建开关：`BACKLIGHT_ENABLE = yes`、`BACKLIGHT_DRIVER = custom`、`RAW_ENABLE = yes` |
| `LICENSE-LUFA.txt` | 键盘固件用到的 LUFA 库许可 |

## 复现编译

环境：QMK Firmware `8c04f471`（2025 年末版本）、`avr-gcc 16.1.0`、Python 3 + QMK CLI（`qmk`）。

1. 准备 QMK 源码树（`qmk_firmware/`，对应 `xiudi/xd60/rev2`）。
2. 把本目录文件复制到 `keyboards/xiudi/xd60/keymaps/classic/`：
   `keymap.c`、`effects.h`、`frame.h`、`rules.mk`。
3. 编译：

   ```bash
   make xiudi/xd60/rev2:classic
   ```

   得到 `xiudi_xd60_rev2_classic.hex`，即本项目的 `base.hex`
   （SHA-256：`a912907a28afa5e6e6822c3c302b8d863dfafad2f08a227c2d6b119259ed6d95`）。

> 说明：QMK 的 `keymaps` 符号位于 `0xAC`、大小 1120 字节（8 层 × 5 行 × 14 列 × 2 字节）。
> 配置器运行时只替换 `base.hex` 里的这段键位表，其余程序字节保持 `base.hex` 原样；
> 因此删改 `keymap.c` 里的代码后要同步更新配置器的 `base.hex`，若 `keymaps` 地址变化还需更新
> `xd60_configurator.pyw` 的 `KEYMAP_OFFSET`。

## raw HID 协议摘要（报告长度 32 字节，Windows 读取时可能带 1 字节报告 ID `00`）

| 方向 | 报文 | 说明 |
| --- | --- | --- |
| 键盘 → 电脑 | `58 D6 01 <层号> <layer_state 4B>` | 切层时主动上报 / 查询回复 |
| 电脑 → 键盘 | `58 D6 02` | 查询当前层 |
| 电脑 → 键盘 | `58 D6 05 <off_lo> <off_hi>` | 读取键位表（从字节偏移 `off` 起 24 字节） |
| 键盘 → 电脑 | `58 D6 06 <off_lo> <off_hi> <total_lo> <total_hi> <24B 数据>` | 键位表分块回复；`total = 1120` |
| 电脑 → 键盘 | `58 D6 08` | 取出按键测试事件队列（最多 28 个事件） |
| 键盘 → 电脑 | `58 D6 07 <count> <event…>` | `event = ((row*14 + col) << 1) | 按下?1:0` |
| 电脑 → 键盘 | `58 D6 09` | 清空按键测试事件队列 |

按键事件在 `matrix_scan_user` 中由相邻两次矩阵扫描结果比较得到，与键码 / 当前层无关。
