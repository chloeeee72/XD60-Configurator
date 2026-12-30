// SPDX-License-Identifier: GPL-2.0-or-later
#include QMK_KEYBOARD_H
#include <util/atomic.h>
#include <avr/interrupt.h>
#include <avr/pgmspace.h>
#ifndef BACKLIGHT_CUSTOM
#    error Use the classic custom Timer1 driver
#endif
#include "frame.h"
#include "dynamic_keymap.h"
void xd60_dk_init(void);
#include "effects.h"
#include "raw_hid.h"

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
    [0] = LAYOUT_all(
        KC_ESC, KC_1, KC_2, KC_3, KC_4, KC_5, KC_6, KC_7, KC_8, KC_9, KC_0, KC_MINS, KC_EQL, KC_BSPC, KC_GRV,
        KC_TAB, KC_Q, KC_W, KC_E, KC_R, KC_T, KC_Y, KC_U, KC_I, KC_O, KC_P, KC_LBRC, KC_RBRC, KC_BSLS,
        KC_CAPS, KC_A, KC_S, KC_D, KC_F, KC_G, KC_H, KC_J, KC_K, KC_L, KC_SCLN, KC_QUOT, KC_DEL, KC_ENT,
        KC_LSFT, KC_NO, KC_Z, KC_X, KC_C, KC_V, KC_B, KC_N, KC_M, KC_COMM, KC_DOT, KC_SLSH, KC_RSFT, KC_UP, KC_END,
        KC_LCTL, KC_LGUI, KC_LALT, KC_SPC, MO(1), KC_APP, KC_LEFT, KC_DOWN, KC_RIGHT
    ),
    [1] = LAYOUT_all(
        QK_BOOT, KC_F1, KC_F2, KC_F3, KC_F4, KC_F5, KC_F6, KC_F7, KC_F8, KC_F9, KC_F10, KC_F11, KC_F12, KC_F13, KC_F14,
        KC_NO, MS_WHLU, KC_UP, MS_WHLD, KC_BSPC, KC_HOME, KC_CALC, KC_NO, KC_INS, KC_NO, KC_PSCR, KC_SCRL, KC_PAUS, KC_DEL,
        KC_NO, KC_LEFT, KC_DOWN, KC_RIGHT, KC_DEL, KC_END, KC_PGDN, KC_NO, LIGHT_BANK, LIGHT_POWER, KC_HOME, KC_PGUP, KC_INS, KC_ENT,
        KC_LSFT, KC_NO, LIGHT_TEMPO, KC_APP, KC_NO, LIGHT_PREV, LIGHT_NEXT, KC_VOLD, KC_VOLU, KC_MUTE, KC_END, KC_PGDN, KC_RSFT, LIGHT_UP, KC_END,
        KC_LCTL, KC_LGUI, KC_LALT, KC_SPC, MO(1), KC_APP, KC_HOME, LIGHT_DOWN, KC_END
    ),
    [2] = LAYOUT_all(
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS
    ),
    [3] = LAYOUT_all(
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS
    ),
    [4] = LAYOUT_all(
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS
    ),
    [5] = LAYOUT_all(
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS,
        KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS, KC_TRNS
    )

};

// ---------------------------------------------------------------------------
// 层级状态上报（给 XD60 配置器实时显示当前层用，raw HID 32 字节报告）
//   键盘 -> 电脑: 58 D6 01 <最高活动层> <layer_state 低 4 字节>
//   电脑 -> 键盘: 58 D6 02 ...（查询），键盘回一帧当前状态
// ---------------------------------------------------------------------------
#define XD60_HID_MAGIC0 0x58
#define XD60_HID_MAGIC1 0xD6

static void xd60_send_layer_state(layer_state_t state) {
    uint32_t s = (uint32_t)state;
    uint8_t  buf[32] = {0};
    buf[0] = XD60_HID_MAGIC0;
    buf[1] = XD60_HID_MAGIC1;
    buf[2] = 0x01;
    buf[3] = get_highest_layer(state);
    buf[4] = (uint8_t)(s & 0xFF);
    buf[5] = (uint8_t)((s >> 8) & 0xFF);
    buf[6] = (uint8_t)((s >> 16) & 0xFF);
    buf[7] = (uint8_t)((s >> 24) & 0xFF);
    raw_hid_send(buf, sizeof(buf));
}

layer_state_t layer_state_set_user(layer_state_t state) {
    xd60_send_layer_state(state);
    return state;
}

// ---------------------------------------------------------------------------
// 按键测试 & 键位表回读（复用同一 raw HID 通道，32 字节报告）
//   键盘 -> 电脑:
//     58 D6 06 <off_lo> <off_hi> <total_lo> <total_hi> <24 字节键位表数据>
//     58 D6 07 <count> <event...>    event = ((row*MATRIX_COLS+col)<<1) | (按下?1:0)
//   电脑 -> 键盘:
//     58 D6 05 <off_lo> <off_hi>     读取键位表（从字节偏移 off 起 24 字节；8 层共 1120 字节）
//     58 D6 08                       取出按键事件队列（每次最多 28 个）
//     58 D6 09                       清空按键事件队列
//   键位事件由 matrix_scan_user 比较相邻两次矩阵扫描结果得到，与键码 / 当前层无关
// ---------------------------------------------------------------------------
#define XD60_KEYMAP_CHUNK 24
#define XD60_EVQ_SIZE 32

static volatile uint8_t xd60_evq[XD60_EVQ_SIZE];
static volatile uint8_t xd60_evq_head = 0;
static volatile uint8_t xd60_evq_tail = 0;
static matrix_row_t     xd60_prev_rows[MATRIX_ROWS];

static void xd60_queue_event(uint8_t row, uint8_t col, uint8_t pressed) {
    uint8_t next = (uint8_t)((xd60_evq_head + 1) % XD60_EVQ_SIZE);
    if (next == xd60_evq_tail) {
        return;  // 队列满，丢弃
    }
    xd60_evq[xd60_evq_head] = (uint8_t)((((row * MATRIX_COLS) + col) << 1) | (pressed ? 1 : 0));
    xd60_evq_head = next;
}

// QMK 每次矩阵扫描后调用：比较前后两帧，记录按下 / 松开的位置
void matrix_scan_user(void) {
    for (uint8_t r = 0; r < MATRIX_ROWS; r++) {
        matrix_row_t now  = matrix_get_row(r);
        matrix_row_t diff = now ^ xd60_prev_rows[r];
        if (!diff) {
            continue;
        }
        for (uint8_t c = 0; c < MATRIX_COLS; c++) {
            matrix_row_t bit = (matrix_row_t)1 << c;
            if (diff & bit) {
                xd60_queue_event(r, c, (now & bit) ? 1 : 0);
            }
        }
        xd60_prev_rows[r] = now;
    }
}

static void xd60_send_key_events(void) {
    uint8_t buf[32] = {0};
    uint8_t n       = 0;
    buf[0]          = XD60_HID_MAGIC0;
    buf[1]          = XD60_HID_MAGIC1;
    buf[2]          = 0x07;
    while (xd60_evq_tail != xd60_evq_head && n < 28) {
        buf[4 + n]     = xd60_evq[xd60_evq_tail];
        xd60_evq_tail  = (uint8_t)((xd60_evq_tail + 1) % XD60_EVQ_SIZE);
        n++;
    }
    buf[3] = n;
    raw_hid_send(buf, sizeof(buf));
}

// 动态键位表（EEPROM）首次使用标记：存在 EECONFIG 的 keyboard 字段里，不动用户的灯效设置
#define XD60_DKMAP_TAG 0x58444B31UL

// 在 keyboard_post_init_user() 末尾调用（见 effects.h）
void xd60_dk_init(void) {
    if (eeconfig_read_kb() != XD60_DKMAP_TAG) {
        // 第一次运行本固件（或 EEPROM 被擦除）：用 flash 里的 keymaps 初始化 EEPROM 动态键位表
        dynamic_keymap_reset();
        eeconfig_update_kb(XD60_DKMAP_TAG);
    }
}

static void xd60_send_keymap_chunk(uint16_t off) {
    uint8_t  buf[32] = {0};
    uint8_t  tmp[XD60_KEYMAP_CHUNK] = {0};
    uint16_t total = (uint16_t)(DYNAMIC_KEYMAP_LAYER_COUNT * MATRIX_ROWS * MATRIX_COLS * 2);
    buf[0]         = XD60_HID_MAGIC0;
    buf[1]         = XD60_HID_MAGIC1;
    buf[2]         = 0x06;
    buf[3]         = (uint8_t)(off & 0xFF);
    buf[4]         = (uint8_t)((off >> 8) & 0xFF);
    buf[5]         = (uint8_t)(total & 0xFF);
    buf[6]         = (uint8_t)((total >> 8) & 0xFF);
    dynamic_keymap_get_buffer(off, XD60_KEYMAP_CHUNK, tmp);
    for (uint8_t i = 0; i < XD60_KEYMAP_CHUNK; i++) {
        buf[7 + i] = tmp[i];
    }
    raw_hid_send(buf, sizeof(buf));
}

static void xd60_send_ack(uint8_t type, uint8_t ok) {
    uint8_t buf[32] = {0};
    buf[0]          = XD60_HID_MAGIC0;
    buf[1]          = XD60_HID_MAGIC1;
    buf[2]          = type;
    buf[3]          = ok;
    raw_hid_send(buf, sizeof(buf));
}

void raw_hid_receive(uint8_t *data, uint8_t length) {
    if (length < 3 || data[0] != XD60_HID_MAGIC0 || data[1] != XD60_HID_MAGIC1) {
        return;
    }
    switch (data[2]) {
        case 0x02:
            xd60_send_layer_state(layer_state);
            break;
        case 0x03: {
            // 能力查询：回复 58 D6 04 <proto=1> <layers> <rows> <cols> <flags: bit0=动态键位表 bit1=灯光配置>
            uint8_t buf[32] = {0};
            buf[0]          = XD60_HID_MAGIC0;
            buf[1]          = XD60_HID_MAGIC1;
            buf[2]          = 0x04;
            buf[3]          = 1;
            buf[4]          = DYNAMIC_KEYMAP_LAYER_COUNT;
            buf[5]          = MATRIX_ROWS;
            buf[6]          = MATRIX_COLS;
            buf[7]          = 0x03;
            raw_hid_send(buf, sizeof(buf));
            break;
        }
        case 0x05:
            if (length >= 5) {
                xd60_send_keymap_chunk((uint16_t)(data[3] | ((uint16_t)data[4] << 8)));
            }
            break;
        case 0x08:
            xd60_send_key_events();
            break;
        case 0x09:
            xd60_evq_head = 0;
            xd60_evq_tail = 0;
            break;
        case 0x0A: {
            // 实时写入单个键位：58 D6 0A <layer> <row> <col> <kc_lo> <kc_hi> -> 58 D6 0A <ok>
            if (length >= 8) {
                uint8_t  layer = data[3];
                uint8_t  row   = data[4];
                uint8_t  col   = data[5];
                uint16_t kc    = (uint16_t)(data[6] | ((uint16_t)data[7] << 8));
                bool     ok    = layer < DYNAMIC_KEYMAP_LAYER_COUNT && row < MATRIX_ROWS && col < MATRIX_COLS;
                if (ok) {
                    dynamic_keymap_set_keycode(layer, row, col, kc);
                }
                xd60_send_ack(0x0A, ok ? 1 : 0);
            }
            break;
        }
        case 0x0B: {
            // 灯光配置查询：58 D6 0B -> 58 D6 0C <enabled> <level> <group> <mode> <reaction> <tempo>
            uint8_t st[6];
            uint8_t buf[32] = {0};
            xd60_light_get(st);
            buf[0] = XD60_HID_MAGIC0;
            buf[1] = XD60_HID_MAGIC1;
            buf[2] = 0x0C;
            for (uint8_t i = 0; i < 6; i++) {
                buf[3 + i] = st[i];
            }
            raw_hid_send(buf, sizeof(buf));
            break;
        }
        case 0x0D:
            // 设置灯光：58 D6 0D <enabled> <level> <group> <mode> <reaction> <tempo> -> 58 D6 0D <ok>
            if (length >= 9) {
                uint8_t ok = xd60_light_set(data[3], data[4], data[5], data[6], data[7], data[8]);
                xd60_send_ack(0x0D, ok);
            }
            break;
        default:
            break;
    }
}
