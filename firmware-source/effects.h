// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <stdint.h>
#include <stdbool.h>

#if defined(RGBLIGHT_ENABLE) || defined(RGB_MATRIX_ENABLE) || defined(BACKLIGHT_BREATHING) || BACKLIGHT_LEVELS != 6
#    error Requires XD60 six-level monochrome Timer 1 backlight
#endif
#if (defined(BACKLIGHT_PWM_TIMER) && BACKLIGHT_PWM_TIMER != 1) || (defined(BACKLIGHT_RESOLUTION) && BACKLIGHT_RESOLUTION != 65535)
#    error Expected default 16-bit Timer 1
#endif

enum { LIGHT_POWER = QK_USER_0, LIGHT_PREV, LIGHT_NEXT, LIGHT_UP, LIGHT_DOWN, LIGHT_TEMPO, LIGHT_BANK };
enum { STEADY = 0, MODE_COUNT = 4, PATTERN_COUNT = 5, TEMPO_COUNT = 3 };
#define LIGHT_TAG 0x58445200UL
typedef struct { uint8_t ticks, target; } segment_t;
// Each cycle begins and ends at 100%. The tempo controls the tick length.
// Flash-resident rows contain (duration, target %) pairs, padded with zeros.
static const segment_t PROGMEM waves[PATTERN_COUNT][7] = {
    [0] = {{0, 100}}, // 常亮
    [1] = {{40, 0}, {40, 100}}, // 柔和呼吸
    [2] = {{7, 0}, {6, 80}, {8, 0}, {22, 0}, {7, 100}}, // 双心跳
    [3] = {{12, 9}, {10, 73}, {11, 5}, {10, 48}, {13, 0}, {16, 0}, {13, 100}}, // 涟漪
    [4] = {{6, 0}, {7, 100}, {6, 0}, {7, 100}, {6, 0}, {26, 0}, {7, 100}}, // 三连拍
};
static const uint8_t PROGMEM periods[PATTERN_COUNT] = {0, 80, 50, 85, 65};
static uint8_t mode, tempo;
static uint16_t peak;
static uint32_t origin, last_frame;

static uint8_t tick_ms(void) {
    return tempo == 1 ? 38 : tempo == 2 ? 75 : 50;
}
static uint16_t period_ms(uint8_t m) {
    return (uint16_t)pgm_read_byte(&periods[m]) * tick_ms();
}
static uint16_t envelope(uint8_t m, uint16_t elapsed) {
    uint16_t start = 256;
    for (uint8_t i=0; i<7; ++i) {
        uint16_t span = (uint16_t)pgm_read_byte(&waves[m][i].ticks) * tick_ms();
        if (!span) break;
        uint16_t end = (pgm_read_byte(&waves[m][i].target) * 256U + 50U) / 100U;
        if (elapsed < span) {
            uint32_t x = ((uint32_t)elapsed << 8) / span;
            uint32_t weight = (x * x * (768 - 2 * x) + 32768UL) >> 16;
            return (start * (256UL - weight) + end * weight + 128UL) >> 8;
        }
        elapsed -= span;
        start = end;
    }
    return 256;
}

enum { TOUCH, AFTERGLOW, BUILDUP, INVERSE, IDLE, ACCENT, REACTION_COUNT };
static bool reactive, active;
static bool bank_held;
static uint8_t selection_keys;
static uint8_t reaction;
static uint16_t held[MATRIX_ROWS], strength;
static uint32_t hit;
#define SETTINGS_TAG 0x584B0000UL

// Six QMK-calibrated brightness ceilings. Never load the ceiling as an
// intermediate value when resuming after a black frame.
static const uint16_t PROGMEM limits[7]={0,1457,4393,11663,21295,39365,65535};
static uint16_t duty(uint16_t top, uint16_t fraction) {
    uint16_t pwm=((uint32_t)top*fraction*fraction)>>16;
    return pwm<160 ? 0 : pwm;
}
static uint16_t displayed;
static uint32_t updated;
static void output(uint16_t fraction, uint32_t now) {
    // Upward slew limit per elapsed millisecond. No stored credit at zero.
    // Even after a long idle the first visible frame starts near black.
    uint32_t dt=now-updated;
    updated=now;
    if (dt>10) dt=10;
    uint16_t ceiling=displayed+(uint16_t)dt*3;
    displayed=fraction<ceiling ? fraction : ceiling;
    set_output(duty(peak,displayed));
}

static bool keys_down(void) {
    for (uint8_t i=0;i<MATRIX_ROWS;i++) if (held[i]) return true;
    return false;
}

static uint16_t response(uint32_t now) {
    if (!active) return reaction==INVERSE ? 256 : 0;
    uint32_t age=now-hit;
    if (reaction==TOUCH) return keys_down() ? 256 : 0;
    if ((reaction==IDLE || reaction==INVERSE) && keys_down())
        return reaction==IDLE ? 256 : 0;
    uint8_t tick=tick_ms();
    uint16_t hold=0, fade=0;
    switch (reaction) {
        case AFTERGLOW: hold=2*tick; fade=20*tick; break;
        case BUILDUP: hold=3*tick; fade=34*tick; break;
        case INVERSE: hold=2*tick; fade=10*tick; break;
        case IDLE: hold=400U*tick; fade=40U*tick; break;
        case ACCENT:
            // Play a single phrase. Cut at its final dark rest, before the loop ramps up.
            if (age >= (uint32_t)period_ms((uint8_t)strength) - (strength==3 ? 13U : 7U)*tick) {
                active=false;
                return 0;
            }
            return envelope((uint8_t)strength,(uint16_t)age);
        default: return 0;
    }
    if (age>=(uint32_t)hold+fade) {
        active=false;
        return reaction==INVERSE ? 256 : 0;
    }
    uint16_t remaining=age<hold ? 256 : 256-((age-hold)*256UL/fade);
    if (reaction==INVERSE) return 256-remaining;
    if (reaction==BUILDUP) return ((uint32_t)strength*remaining)>>8;
    return remaining;
}

static void react_to_key(uint16_t code, keyrecord_t *record) {
    if (!reactive || !peak || !is_backlight_enabled() || code==KC_NO || code==MO(1)) return;
    uint8_t row=record->event.key.row, col=record->event.key.col;
    if (row>=MATRIX_ROWS || col>=MATRIX_COLS) return;
    uint16_t bit=(uint16_t)1<<col;
    uint32_t now=timer_read32();
    if (record->event.pressed) {
        if (reaction==BUILDUP) {
            uint16_t next=response(now)+64;
            // Keep the first tap visible above the 160-tick cutoff at level 1.
            if (next<104) next=104;
            strength=next>256 ? 256 : next;
        } else if (reaction==ACCENT) {
            strength=code==KC_SPC ? 4 : code==KC_ENT ? 3 : 2;
        }
        held[row]|=bit;
        active=true;
        hit=now;
    } else {
        if (!(held[row]&bit)) return;
        held[row]&=~bit;
        if (!keys_down() && (reaction==IDLE || reaction==INVERSE)) hit=now;
        if (!keys_down() && reaction==TOUCH) active=false;
    }
    output(response(now),now);
}

static void restart_effect(void) {
    peak=0;
    strength=0;
    active=false;
    for (uint8_t i=0;i<MATRIX_ROWS;i++) held[i]=0;
    if (is_backlight_enabled() && get_backlight_level()) {
        peak=pgm_read_word(&limits[get_backlight_level()]);
    }
    origin=last_frame=updated=timer_read32();
    displayed=0;
    set_output(0);
}

// raw HID 灯光配置：供配置器「灯光效果」界面读取 / 设置当前灯光状态
// out: [0]=enabled, [1]=level(1..6), [2]=group(0=自动灯效 / 1=按键联动), [3]=mode, [4]=reaction, [5]=tempo
void xd60_light_get(uint8_t *out) {
    out[0]=(is_backlight_enabled() && get_backlight_level()) ? 1 : 0;
    out[1]=get_backlight_level();
    out[2]=reactive ? 1 : 0;
    out[3]=mode;
    out[4]=reaction;
    out[5]=tempo;
}

uint8_t xd60_light_set(uint8_t enabled, uint8_t level, uint8_t group, uint8_t m, uint8_t r, uint8_t sp) {
    if (level<1 || level>BACKLIGHT_LEVELS) return 0;
    if (m>=MODE_COUNT || r>=REACTION_COUNT || sp>=TEMPO_COUNT) return 0;
    mode=m;
    reaction=r;
    tempo=sp;
    reactive=group ? true : false;
    if (!enabled) {
        if (is_backlight_enabled()) backlight_disable();
        peak=0;
    } else if (!is_backlight_enabled() || get_backlight_level()!=level) {
        backlight_level(level);
    }
    eeconfig_update_user(SETTINGS_TAG | ((uint32_t)reactive<<11) | ((uint32_t)(reaction&7)<<8) | ((uint32_t)(tempo&15)<<4) | (uint32_t)(mode==3 ? 6 : mode));
    restart_effect();
    return 1;
}

void keyboard_post_init_user(void) {
    uint32_t saved=eeconfig_read_user();
    uint8_t m=saved&15, speed=(saved>>4)&15, r=(saved>>8)&7;
    bool old=(saved & 0xffffff00UL)==LIGHT_TAG;
    bool valid=(saved & 0xfffff000UL)==SETTINGS_TAG && r<REACTION_COUNT;
    if (m>=15 || speed>=TEMPO_COUNT) old=valid=false;
    // Preserve old slots 0,1,2,6. Removed rhythms fall back to smooth.
    if (m==6) m=3;
    else if (m>=3) m=1;
    mode=valid||old ? m : STEADY;
    tempo=valid||old ? speed : 0;
    reaction=valid ? r : TOUCH;
    reactive=valid && (saved & 0x800);
    restart_effect();
    xd60_dk_init();
}
void suspend_wakeup_init_user(void) {
    bank_held=false;
    selection_keys=0;
    restart_effect();
}

void housekeeping_task_user(void) {
    if (!peak || !is_backlight_enabled() || !get_backlight_level()) return;
    uint32_t now=timer_read32();
    if (now-last_frame<5) return;
    last_frame=now;
    if (reactive) {
        output(response(now),now);
        return;
    }
    if (mode==STEADY) {
        if (displayed!=256) output(256,now);
        return;
    }
    uint16_t period=period_ms(mode);
    uint32_t elapsed=now-origin;
    if (elapsed>=period) {
        elapsed%=period;
        origin=now-elapsed;
    }
    output(envelope(mode,(uint16_t)elapsed),now);
}

bool process_record_user(uint16_t code, keyrecord_t *record) {
    // Fn+1..6 normally send F1..F6. While holding Fn+K, select a
    // specific reaction. Consume the matching release in any order.
    bool direct=false;
    if (code>=KC_F1 && code<=KC_F6) {
        uint8_t mask=1U<<(code-KC_F1);
        if (!record->event.pressed && (selection_keys&mask)) {
            selection_keys&=~mask;
            return false;
        }
        if (bank_held && record->event.pressed) {
            selection_keys|=mask;
            reaction=code-KC_F1;
            reactive=true;
            direct=true;
            code=LIGHT_BANK;
        }
    }
    if (code<LIGHT_POWER || code>LIGHT_BANK) {
        react_to_key(code,record);
        return true;
    }
    if (code==LIGHT_BANK && !direct) bank_held=record->event.pressed;
    if (!record->event.pressed) return false;
    uint8_t level=get_backlight_level();
    bool on=is_backlight_enabled() && level;
    if (!level) level=1;
    if (code==LIGHT_POWER && on) {
        backlight_disable();
        peak=0;
        return false;
    }
    uint8_t *index=reactive ? &reaction : &mode;
    uint8_t count=reactive ? REACTION_COUNT : MODE_COUNT;
    switch (code) {
        case LIGHT_BANK: if (!direct) reactive=!reactive; break;
        case LIGHT_NEXT: *index=(*index+1)%count; break;
        case LIGHT_PREV: *index=*index ? *index-1 : count-1; break;
        case LIGHT_TEMPO: tempo=(tempo+1)%TEMPO_COUNT; break;
        case LIGHT_UP: if (level<BACKLIGHT_LEVELS) ++level; break;
        case LIGHT_DOWN: if (level>1) --level; break;
    }
    if (!on || level!=get_backlight_level()) backlight_level(level);
    if (on && (code==LIGHT_UP || code==LIGHT_DOWN)) {
        peak=pgm_read_word(&limits[level]);
        set_output(duty(peak,displayed));
        return false;
    }
    if (code==LIGHT_NEXT || code==LIGHT_PREV || code==LIGHT_TEMPO || code==LIGHT_BANK)
        eeconfig_update_user(SETTINGS_TAG | ((uint32_t)reactive<<11) | (reaction<<8) | (tempo<<4) | (mode==3 ? 6 : mode));
    restart_effect();
    return false;
}
