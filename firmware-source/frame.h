// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
// Timer 1 free runs at 16 MHz (244 Hz frames). Normal mode gives immediate
// OCR1A updates. Only the overflow ISR may switch the active-low LED on.
// Changes made between frames never enable the pin or re-arm a stale IRQ.
static volatile uint16_t requested_pwm;
static void set_output(uint16_t value) {
    ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
        requested_pwm=value;
        if (!value) gpio_write_pin_high(BACKLIGHT_PIN);
    }
}

ISR(TIMER1_COMPA_vect) {
    gpio_write_pin_high(BACKLIGHT_PIN);
}
ISR(TIMER1_OVF_vect) {
    uint16_t target=requested_pwm;
    TIMSK1 &= ~_BV(OCIE1A);
    if (target==UINT16_MAX) {
        gpio_write_pin_low(BACKLIGHT_PIN);
        return;
    }
    gpio_write_pin_high(BACKLIGHT_PIN);
    if (!target) return;
    OCR1A=target;
    TIFR1=_BV(OCF1A);
    // Missed deadline? Skip the pulse. Never light after the off edge.
    uint16_t elapsed=TCNT1;
    if (elapsed>=target || (uint16_t)(target-elapsed)<80U) return;
    TIMSK1 |= _BV(OCIE1A);
    gpio_write_pin_low(BACKLIGHT_PIN);
}

// QMK owns the persistent level and the power switch. Nonzero levels
// are rendered exclusively by the effect engine, including on wake.
void backlight_set(uint8_t value) {
    if (!value) set_output(0);
}
void backlight_init_ports(void) {
    ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
        gpio_write_pin_high(BACKLIGHT_PIN);
        gpio_set_pin_output(BACKLIGHT_PIN);
        TCCR1B=0;
        TCCR1A=0;
        TCNT1=0;
        OCR1A=0;
        requested_pwm=0;
        TIFR1=_BV(OCF1A)|_BV(TOV1);
        TIMSK1=_BV(TOIE1);
        TCCR1B=_BV(CS10);
    }
    backlight_init();
}
