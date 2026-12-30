# pragma once

// ATmega32U4 只有 1 KB EEPROM：动态键位表 6 层 × 5 行 × 14 列 × 2 字节 = 840 字节，
// 加 EECONFIG 36 字节和宏缓冲区 148 字节，刚好放得下；7 层及以上会超出 EEPROM。
#    define DYNAMIC_KEYMAP_LAYER_COUNT 6
