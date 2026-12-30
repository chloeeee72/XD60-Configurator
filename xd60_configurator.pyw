# -*- coding: utf-8 -*-
"""XD60 键盘配置器

轻量级 QMK 键位 / 配列编辑器：
  - 可视化点击键盘改键（直接按下新功能键即可捕获，或从列表选择）
  - 多配列预设（分裂退格 / ISO 新增键 / 分裂左 Shift / 61 键 ANSI 等）
  - 6 层键位（基础层、Fn 层、第 3–6 层），支持 MO/TG/TO/OSL/DF 切层键；改键通过 raw HID 实时写入键盘 EEPROM（类 VIA）
  - 运行时直接生成固件（替换 base.hex 中的键位表），并调用 dfu-programmer 烧录
"""

import os
import re
import sys
import json
import struct
import subprocess
import threading
import time
import queue
import tempfile
import ctypes
import ctypes.wintypes as wt

def _pick_data_dir(base_dir):
    """程序配置 / 快照保存目录：优先 exe 同目录，不可写（如装在 Program Files）时退回 %APPDATA%\\XD60-Configurator"""
    candidates = [base_dir]
    appdata = os.environ.get('APPDATA')
    if appdata:
        candidates.append(os.path.join(appdata, 'XD60-Configurator'))
    for d in candidates:
        try:
            os.makedirs(d, exist_ok=True)
            probe = os.path.join(d, '.write_test_%d' % os.getpid())
            with open(probe, 'w', encoding='ascii') as f:
                f.write('x')
            os.remove(probe)
            return d
        except Exception:
            continue
    return base_dir


if getattr(sys, 'frozen', False):
    # PyInstaller 打包后的单文件 exe：资源在临时解包目录 _MEIPASS，配置保存在 exe 旁边
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    BUNDLE_DIR = getattr(sys, '_MEIPASS', APP_DIR)
    DATA_DIR = _pick_data_dir(APP_DIR)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    BUNDLE_DIR = APP_DIR
    DATA_DIR = APP_DIR

BASE_HEX = os.path.join(BUNDLE_DIR, 'base.hex')
CONFIG_PATH = os.path.join(DATA_DIR, 'config.json')
TOOLS_DIR = os.path.join(BUNDLE_DIR, 'tools')
DFU_PROG = os.path.join(TOOLS_DIR, 'dfu-programmer.exe')
ICON_PATH = os.path.join(BUNDLE_DIR, 'icon.ico')
UI_STATE_PATH = os.path.join(DATA_DIR, 'ui_state.json')       # 窗口位置大小、上次所在层
FLASH_SNAPSHOT_PATH = os.path.join(DATA_DIR, 'last_flash.json')  # 上次成功烧录的键位快照

KEYMAP_OFFSET = 0xAC      # keymaps 符号在 base.hex 中的地址（由编译产物 avr-nm 得到）
LAYERS = 6                # ATmega32U4 只有 1KB EEPROM，动态键位表最多放 6 层（6*5*14*2=840 字节）
ROWS, COLS = 5, 14
MATRIX_SIZE = ROWS * COLS
FLASH_SIZE = 0x7000

# ---------------------------------------------------------------- 主题配色（跟随系统浅色 / 深色）
LIGHT = {
    'BG': '#EEF2F7', 'CARD': '#FFFFFF', 'BORDER': '#DCE3EC', 'TEXT': '#0F172A', 'TEXT2': '#334155',
    'MUTED': '#64748B', 'ACCENT': '#2563EB', 'ACCENT_HOVER': '#1D4ED8', 'GREEN': '#16A34A',
    'AMBER': '#D97706', 'DANGER': '#DC2626', 'BTN_BG': '#E2E8F0', 'BTN_HOVER': '#CBD5E1', 'BTN_FG': '#334155',
    'INPUT_BG': '#F8FAFC', 'CAP_BG': '#EFF6FF', 'CAP_BORDER': '#93C5FD', 'CAP_FG': '#1D4ED8',
    'CAP_ACTIVE_BG': '#DBEAFE', 'CAP_ACTIVE_FG': '#1E40AF', 'PURPLE_BORDER': '#C4B5FD',
    'LAYER_BTN_BG': '#EDE9FE', 'LAYER_BTN_HOVER': '#DDD6FE', 'LAYER_BTN_FG': '#5B21B6',
    'LAYER_BTN_ACTIVE_FG': '#4C1D95', 'LIST_SELECT_BG': '#DBEAFE',
    'DANGER_BG': '#FEF2F2', 'DANGER_BORDER': '#FCA5A5', 'DANGER_FG': '#7F1D1D',
    'WARN_BG': '#FFFBEB', 'WARN_BORDER': '#FCD34D', 'WARN_FG': '#78350F', 'KEY_HOVER_BORDER': '#93C5FD',
    'KEY_SELECTED_BG': '#EFF6FF', 'DISABLED_FG': '#BFDBFE', 'LEGEND_FG': '#94A3B8', 'DEV_OFF': '#94A3B8',
    'TAB_OFF_BG': '#E2E8F0', 'TAB_OFF_FG': '#334155', 'TAB_OFF_HOVER': '#CBD5E1',
    'TILE_ACTIVE_BG': '#EFF6FF', 'TILE_ACTIVE_BORDER': '#2563EB', 'TILE_ACTIVE_TITLE': '#1D4ED8',
    'TILE_ACTIVE_DESC': '#334155', 'SOFT_BG': '#F1F5F9',
}
DARK = {
    'BG': '#0F172A', 'CARD': '#1E293B', 'BORDER': '#334155', 'TEXT': '#F1F5F9', 'TEXT2': '#CBD5E1',
    'MUTED': '#94A3B8', 'ACCENT': '#3B82F6', 'ACCENT_HOVER': '#2563EB', 'GREEN': '#4ADE80',
    'AMBER': '#FBBF24', 'DANGER': '#F87171', 'BTN_BG': '#334155', 'BTN_HOVER': '#475569', 'BTN_FG': '#E2E8F0',
    'INPUT_BG': '#0F172A', 'CAP_BG': '#172554', 'CAP_BORDER': '#3B82F6', 'CAP_FG': '#93C5FD',
    'CAP_ACTIVE_BG': '#1E3A8A', 'CAP_ACTIVE_FG': '#BFDBFE', 'PURPLE_BORDER': '#7C3AED',
    'LAYER_BTN_BG': '#312E81', 'LAYER_BTN_HOVER': '#3730A3', 'LAYER_BTN_FG': '#C4B5FD',
    'LAYER_BTN_ACTIVE_FG': '#DDD6FE', 'LIST_SELECT_BG': '#1E3A8A',
    'DANGER_BG': '#3B1219', 'DANGER_BORDER': '#B91C1C', 'DANGER_FG': '#FECACA',
    'WARN_BG': '#3A2A0A', 'WARN_BORDER': '#B45309', 'WARN_FG': '#FDE68A', 'KEY_HOVER_BORDER': '#60A5FA',
    'KEY_SELECTED_BG': '#1E3A8A', 'DISABLED_FG': '#BFDBFE', 'LEGEND_FG': '#94A3B8', 'DEV_OFF': '#94A3B8',
    'TAB_OFF_BG': '#334155', 'TAB_OFF_FG': '#E2E8F0', 'TAB_OFF_HOVER': '#475569',
    'TILE_ACTIVE_BG': '#1E3A8A', 'TILE_ACTIVE_BORDER': '#60A5FA', 'TILE_ACTIVE_TITLE': '#FFFFFF',
    'TILE_ACTIVE_DESC': '#BFDBFE', 'SOFT_BG': '#172033',
}
THEME = 'light'
PALETTE = dict(LIGHT)


def apply_theme(name):
    """切换配色：把当前主题的颜色写入同名全局变量，之后新建/重绘的界面都用新颜色"""
    global THEME, PALETTE
    THEME = 'dark' if name == 'dark' else 'light'
    PALETTE = dict(DARK if THEME == 'dark' else LIGHT)
    globals().update(PALETTE)


def system_theme():
    """读取 Windows 的「应用模式」：浅色 / 深色"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
            val, _ = winreg.QueryValueEx(k, 'AppsUseLightTheme')
        return 'light' if int(val) else 'dark'
    except Exception:
        return 'light'


apply_theme('light')


def F(size, bold=False):
    return ('Microsoft YaHei UI', size, 'bold' if bold else 'normal')


def setup_ttk(root):
    """让 ttk 的下拉框 / 滚动条 / 进度条跟随当前主题"""
    from tkinter import ttk
    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except Exception:
        pass
    try:
        root.option_add('*TCombobox*Listbox.background', INPUT_BG)
        root.option_add('*TCombobox*Listbox.foreground', TEXT)
        root.option_add('*TCombobox*Listbox.selectBackground', ACCENT)
        root.option_add('*TCombobox*Listbox.selectForeground', '#FFFFFF')
        root.option_add('*TCombobox*Listbox.font', F(10))
    except Exception:
        pass
    style.configure('XD.TCombobox', fieldbackground=INPUT_BG, background=BTN_BG, foreground=TEXT,
                    arrowcolor=TEXT, bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                    selectbackground=LIST_SELECT_BG, selectforeground=TEXT, padding=3)
    style.map('XD.TCombobox',
              fieldbackground=[('readonly', INPUT_BG), ('disabled', BG)],
              foreground=[('readonly', TEXT)],
              selectbackground=[('readonly', LIST_SELECT_BG)],
              selectforeground=[('readonly', TEXT)],
              background=[('active', BTN_HOVER), ('pressed', BTN_HOVER)],
              arrowcolor=[('active', ACCENT)])
    style.configure('XD.Vertical.TScrollbar', background=BTN_HOVER, troughcolor=BG, bordercolor=BG,
                    lightcolor=BTN_HOVER, darkcolor=BTN_HOVER, arrowcolor=MUTED, relief='flat', gripcount=0)
    style.map('XD.Vertical.TScrollbar', background=[('active', MUTED)])
    style.configure('XD.Horizontal.TProgressbar', background=ACCENT, troughcolor=BORDER, bordercolor=BORDER,
                    lightcolor=ACCENT, darkcolor=ACCENT)


# ---------------------------------------------------------------- 物理键位几何
# (槽位, 矩阵行, 矩阵列, x, y, 宽, 高) —— 来自 XD60 rev2 info.json 的 LAYOUT_all
SLOT_GEOM = [
    (0, 0, 0, 0, 0, 1, 1), (1, 0, 1, 1, 0, 1, 1), (2, 0, 2, 2, 0, 1, 1), (3, 0, 3, 3, 0, 1, 1),
    (4, 0, 4, 4, 0, 1, 1), (5, 0, 5, 5, 0, 1, 1), (6, 0, 6, 6, 0, 1, 1), (7, 0, 7, 7, 0, 1, 1),
    (8, 0, 8, 8, 0, 1, 1), (9, 0, 9, 9, 0, 1, 1), (10, 0, 10, 10, 0, 1, 1), (11, 0, 11, 11, 0, 1, 1),
    (12, 0, 12, 12, 0, 1, 1), (13, 0, 13, 13, 0, 1, 1), (14, 4, 9, 14, 0, 1, 1), (15, 1, 0, 0, 1, 1.5, 1),
    (16, 1, 1, 1.5, 1, 1, 1), (17, 1, 2, 2.5, 1, 1, 1), (18, 1, 3, 3.5, 1, 1, 1), (19, 1, 4, 4.5, 1, 1, 1),
    (20, 1, 5, 5.5, 1, 1, 1), (21, 1, 6, 6.5, 1, 1, 1), (22, 1, 7, 7.5, 1, 1, 1), (23, 1, 8, 8.5, 1, 1, 1),
    (24, 1, 9, 9.5, 1, 1, 1), (25, 1, 10, 10.5, 1, 1, 1), (26, 1, 11, 11.5, 1, 1, 1), (27, 1, 12, 12.5, 1, 1, 1),
    (28, 1, 13, 13.5, 1, 1.5, 1), (29, 2, 0, 0, 2, 1.75, 1), (30, 2, 1, 1.75, 2, 1, 1), (31, 2, 2, 2.75, 2, 1, 1),
    (32, 2, 3, 3.75, 2, 1, 1), (33, 2, 4, 4.75, 2, 1, 1), (34, 2, 5, 5.75, 2, 1, 1), (35, 2, 6, 6.75, 2, 1, 1),
    (36, 2, 7, 7.75, 2, 1, 1), (37, 2, 8, 8.75, 2, 1, 1), (38, 2, 9, 9.75, 2, 1, 1), (39, 2, 10, 10.75, 2, 1, 1),
    (40, 2, 11, 11.75, 2, 1, 1), (41, 2, 12, 12.75, 2, 1, 1), (42, 2, 13, 13.75, 2, 1.25, 1), (43, 3, 0, 0, 3, 1, 1),
    (44, 3, 1, 1, 3, 1, 1), (45, 3, 2, 2, 3, 1, 1), (46, 3, 3, 3, 3, 1, 1), (47, 3, 4, 4, 3, 1, 1),
    (48, 3, 5, 5, 3, 1, 1), (49, 3, 6, 6, 3, 1, 1), (50, 3, 7, 7, 3, 1, 1), (51, 3, 8, 8, 3, 1, 1),
    (52, 3, 9, 9, 3, 1, 1), (53, 3, 10, 10, 3, 1, 1), (54, 3, 11, 11, 3, 1, 1), (55, 4, 7, 12, 3, 1, 1),
    (56, 3, 13, 13, 3, 1, 1), (57, 3, 12, 14, 3, 1, 1), (58, 4, 0, 0, 4, 1.25, 1), (59, 4, 1, 1.25, 4, 1.25, 1),
    (60, 4, 2, 2.5, 4, 1.25, 1), (61, 4, 5, 3.75, 4, 6.25, 1), (62, 4, 10, 10, 4, 1, 1), (63, 4, 11, 11, 4, 1, 1),
    (64, 4, 8, 12, 4, 1, 1), (65, 4, 12, 13, 4, 1, 1), (66, 4, 13, 14, 4, 1, 1),
]
SLOT_MATRIX = {s[0]: (s[1], s[2]) for s in SLOT_GEOM}

LEGENDS = [
    'Esc', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '-', '=', 'Bksp', '`',
    'Tab', 'Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P', '[', ']', '\\',
    'Caps', 'A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', ';', "'", '新键', 'Enter',
    'Shift', 'ISO', 'Z', 'X', 'C', 'V', 'B', 'N', 'M', ',', '.', '/', 'RShift', '↑', 'Del',
    'Ctrl', 'Win', 'Alt', 'Space', 'Fn', 'Menu', '←', '↓', '→',
]

# 配列： (分裂退格, 新增键, 分裂左Shift)；61 ANSI 单独处理
PRESET_FLAGS = {
    '65key': (0, 1, 0),
    '64': (0, 0, 0),
    '65bs': (1, 0, 0),
    '65shift': (0, 0, 1),
    '66bskey': (1, 1, 0),
    '66bsshift': (1, 0, 1),
    '66keyshift': (0, 1, 1),
    '67': (1, 1, 1),
    '61ansi': None,
}
LAYOUT_NAMES = [
    ('65key', '65键 · 当前板（新增键）'),
    ('64', '64键 · 标准（无新增键）'),
    ('65bs', '65键 · 分裂退格'),
    ('65shift', '65键 · 分裂左Shift'),
    ('66bskey', '66键 · 分裂退格 + 新增键'),
    ('66bsshift', '66键 · 分裂退格 + 分裂左Shift'),
    ('66keyshift', '66键 · 新增键 + 分裂左Shift'),
    ('67', '67键 · 全配列'),
    ('61ansi', '61键 · ANSI 标准'),
]
ANSI61_PRESENT = set(list(range(0, 14)) + list(range(15, 29)) + list(range(29, 41)) +
                     [42, 43] + list(range(45, 55)) + [56, 58, 59, 60, 61, 62, 63, 65, 66])
ANSI61_GEOM = {
    13: (13, 0, 2, 1), 42: (12.75, 2, 2.25, 1), 43: (0, 3, 2.25, 1), 56: (12.25, 3, 2.75, 1),
    62: (10, 4, 1.25, 1), 63: (11.25, 4, 1.25, 1), 65: (12.5, 4, 1.25, 1), 66: (13.75, 4, 1.25, 1),
}


def layout_geometry(layout_id):
    """返回当前配列下实际存在的键位 [(slot, x, y, w, h), ...]"""
    out = []
    if layout_id == '61ansi':
        for slot, r, c, x, y, w, h in SLOT_GEOM:
            if slot not in ANSI61_PRESENT:
                continue
            if slot in ANSI61_GEOM:
                x, y, w, h = ANSI61_GEOM[slot]
            out.append((slot, x, y, w, h))
        return out
    flags = PRESET_FLAGS.get(layout_id)
    bs, key, shift = flags if flags else (0, 1, 0)
    for slot, r, c, x, y, w, h in SLOT_GEOM:
        if slot == 14 and not bs:
            continue
        if slot == 41 and not key:
            continue
        if slot == 44 and not shift:
            continue
        if slot == 13 and not bs:
            w = 2
        if slot == 43 and not shift:
            w = 2
        if slot == 42 and not key:
            x, w = 12.75, 2.25
        out.append((slot, x, y, w, h))
    return out


# ---------------------------------------------------------------- 键码表
COMMON_KEYS = [
    (0x0029, 'Esc', '退出键 Esc'), (0x002B, 'Tab', '制表键 Tab'), (0x0039, 'Caps', '大写锁定 CapsLock'),
    (0x00E1, 'LShift', '左 Shift'), (0x00E5, 'RShift', '右 Shift'),
    (0x00E0, 'LCtrl', '左 Ctrl'), (0x00E4, 'RCtrl', '右 Ctrl'),
    (0x00E2, 'LAlt', '左 Alt'), (0x00E6, 'RAlt', '右 Alt'),
    (0x00E3, 'Win', '左 Win / GUI'), (0x00E7, 'RWin', '右 Win / GUI'),
    (0x002C, 'Space', '空格 Space'), (0x0028, 'Enter', '回车 Enter'), (0x002A, 'Bksp', '退格 Backspace'),
    (0x004C, 'Del', '删除 Delete'), (0x0049, 'Ins', '插入 Insert'), (0x004A, 'Home', '行首 Home'),
    (0x004D, 'End', '行尾 End'), (0x004B, 'PgUp', '上一页 PageUp'), (0x004E, 'PgDn', '下一页 PageDown'),
    (0x0052, '↑', '上方向键 Up'), (0x0051, '↓', '下方向键 Down'),
    (0x0050, '←', '左方向键 Left'), (0x004F, '→', '右方向键 Right'),
    (0x0046, 'PrtSc', '截屏 PrintScreen'), (0x0047, 'ScrLk', '滚动锁定 ScrollLock'),
    (0x0048, 'Pause', '暂停 Pause'), (0x0065, 'Menu', '菜单键 Application'),
]


def _build_keycodes():
    K = []

    def add(code, label, cat, desc):
        K.append((code, label, cat, desc))

    for code, label, desc in COMMON_KEYS:
        add(code, label, '常用', desc)
    for i, ch in enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZ'):
        add(0x04 + i, ch, '字母', '字母 ' + ch)
    for i, ch in enumerate('1234567890'):
        add(0x1E + i, ch, '数字', '数字 ' + ch)
    for code, label, desc in [
        (0x002D, '-', '减号 / 下划线'), (0x002E, '=', '等号 / 加号'),
        (0x002F, '[', '左方括号'), (0x0030, ']', '右方括号'), (0x0031, '\\', '反斜杠'),
        (0x0032, '#', '非美式井号 #'), (0x0033, ';', '分号'), (0x0034, "'", '单引号'),
        (0x0035, '`', '反引号 / 波浪号'), (0x0036, ',', '逗号'), (0x0037, '.', '句号'),
        (0x0038, '/', '斜杠'), (0x0064, '\\', '非美式反斜杠'),
    ]:
        add(code, label, '符号', desc)
    for i in range(1, 13):
        add(0x3A + i - 1, 'F%d' % i, '功能键', '功能键 F%d' % i)
    for i in range(13, 25):
        add(0x68 + i - 13, 'F%d' % i, '功能键', '功能键 F%d' % i)
    for code, label, desc in [
        (0x0053, 'NumLk', '数字锁定 NumLock'), (0x0074, 'Exec', 'Execute'), (0x0075, 'Help', 'Help'),
        (0x0076, 'Menu', 'Menu'), (0x0077, 'Sel', 'Select'), (0x0078, 'Stop', 'Stop'),
        (0x0079, 'Again', 'Again'), (0x007A, 'Undo', '撤销 Undo'), (0x007B, 'Cut', '剪切 Cut'),
        (0x007C, 'Copy', '复制 Copy'), (0x007D, 'Paste', '粘贴 Paste'), (0x007E, 'Find', '查找 Find'),
    ]:
        add(code, label, '控制', desc)
    for code, label, desc in [
        (0x0054, 'Num /', '小键盘 /'), (0x0055, 'Num *', '小键盘 *'), (0x0056, 'Num -', '小键盘 -'),
        (0x0057, 'Num +', '小键盘 +'), (0x0058, 'Num Ent', '小键盘 Enter'), (0x0067, 'Num =', '小键盘 ='),
        (0x0059, 'Num 1', '小键盘 1'), (0x005A, 'Num 2', '小键盘 2'), (0x005B, 'Num 3', '小键盘 3'),
        (0x005C, 'Num 4', '小键盘 4'), (0x005D, 'Num 5', '小键盘 5'), (0x005E, 'Num 6', '小键盘 6'),
        (0x005F, 'Num 7', '小键盘 7'), (0x0060, 'Num 8', '小键盘 8'), (0x0061, 'Num 9', '小键盘 9'),
        (0x0062, 'Num 0', '小键盘 0'), (0x0063, 'Num .', '小键盘 .'),
    ]:
        add(code, label, '小键盘', desc)
    for code, label, desc in [
        (0x00A5, '电源', '系统电源 Power'), (0x00A6, '睡眠', '系统睡眠 Sleep'), (0x00A7, '唤醒', '系统唤醒 Wake'),
        (0x00A8, '静音', '静音 Mute'), (0x00A9, '音量+', '音量加 Volume Up'), (0x00AA, '音量-', '音量减 Volume Down'),
        (0x00AB, '下一曲', '下一曲 Next Track'), (0x00AC, '上一曲', '上一曲 Prev Track'),
        (0x00AD, '停止', '停止播放 Stop'), (0x00AE, '播放/暂停', '播放 / 暂停 Play Pause'),
        (0x00AF, '媒体选择', 'Media Select'), (0x00B0, '弹出', '弹出光驱 Eject'),
        (0x00B1, '邮件', '打开邮件 Mail'), (0x00B2, '计算器', '计算器 Calculator'),
        (0x00B3, '我的电脑', '我的电脑 My Computer'), (0x00B4, '浏览器搜索', '浏览器搜索'),
        (0x00B5, '浏览器主页', '浏览器主页'), (0x00B6, '浏览器后退', '浏览器后退'),
        (0x00B7, '浏览器前进', '浏览器前进'), (0x00B8, '浏览器停止', '浏览器停止'),
        (0x00B9, '浏览器刷新', '浏览器刷新'), (0x00BA, '浏览器收藏', '浏览器收藏'),
        (0x00BB, '快进', '媒体快进'), (0x00BC, '快退', '媒体快退'),
        (0x00BD, '亮度+', '屏幕亮度加'), (0x00BE, '亮度-', '屏幕亮度减'),
        (0x0236, '倍速-', 'Shift + , 网页播放器减速（B站 / YouTube 倍速降一档）'),
        (0x0237, '倍速+', 'Shift + . 网页播放器加速（B站 / YouTube 倍速升一档）'),
    ]:
        add(code, label, '媒体/系统', desc)
    for code, label, desc in [
        (0x00CD, '鼠标↑', '鼠标指针向上'), (0x00CE, '鼠标↓', '鼠标指针向下'),
        (0x00CF, '鼠标←', '鼠标指针向左'), (0x00D0, '鼠标→', '鼠标指针向右'),
        (0x00D1, '左键', '鼠标左键'), (0x00D2, '右键', '鼠标右键'), (0x00D3, '中键', '鼠标中键'),
        (0x00D4, '侧键1', '鼠标侧键 4'), (0x00D5, '侧键2', '鼠标侧键 5'),
        (0x00D9, '滚轮↑', '鼠标滚轮向上'), (0x00DA, '滚轮↓', '鼠标滚轮向下'),
        (0x00DB, '滚轮←', '鼠标滚轮向左'), (0x00DC, '滚轮→', '鼠标滚轮向右'),
    ]:
        add(code, label, '鼠标', desc)
    for n in range(LAYERS):
        add(0x5220 | n, 'MO(%d)' % n, '层级', '按住时临时切到第 %d 层' % (n + 1))
        add(0x5260 | n, 'TG(%d)' % n, '层级', '按一下切换第 %d 层（开/关）' % (n + 1))
        add(0x5200 | n, 'TO(%d)' % n, '层级', '直接切到第 %d 层' % (n + 1))
        add(0x5280 | n, 'OSL(%d)' % n, '层级', '点一下后临时生效一次第 %d 层' % (n + 1))
        add(0x5240 | n, 'DF(%d)' % n, '层级', '把默认层设为第 %d 层' % (n + 1))
    for code, label, desc in [
        (0x7E40, '灯开关', '背光开 / 关（Classic 灯光）'), (0x7E41, '灯上一', '上一种灯效'),
        (0x7E42, '灯下一', '下一种灯效'), (0x7E43, '灯亮+', '背光亮度加一档'),
        (0x7E44, '灯亮-', '背光亮度减一档'), (0x7E45, '灯速度', '切换灯效速度'),
        (0x7E46, '灯切组', '自动灯效组 / 按键联动组'),
    ]:
        add(code, label, '灯光', desc)
    add(0x0000, '×', '特殊', '空键（没有任何功能）KC_NO')
    add(0x0001, '▽', '特殊', '透明键（沿用下层键位）KC_TRNS')
    add(0x7C00, 'BOOT', '特殊', '进入烧录模式（Bootloader）QK_BOOT')
    return K


KEYCODES = _build_keycodes()
CATEGORIES = ['常用', '全部', '字母', '数字', '符号', '功能键', '控制', '小键盘', '媒体/系统', '鼠标', '层级', '灯光', '特殊']
NAME = {}
for _c, _l, _cat, _d in KEYCODES:
    NAME.setdefault(_c, (_l, _cat, _d))


def kc_label(code):
    return NAME.get(code, ('0x%04X' % code, '', ''))[0]


def kc_desc(code):
    return NAME.get(code, ('0x%04X' % code, '', '未知键码'))[2]


KEY_PALETTES = {
    'light': {
        'empty': ('#F1F5F9', '#94A3B8', '#CBD5E1'), 'trns': ('#F8FAFC', '#94A3B8', '#CBD5E1'),
        'layer': ('#EDE9FE', '#5B21B6', '#C4B5FD'), 'lighting': ('#FEF3C7', '#92400E', '#FCD34D'),
        'boot': ('#FEE2E2', '#B91C1C', '#FCA5A5'), 'system': ('#E0F2FE', '#075985', '#7DD3FC'),
        'media2': ('#DCFCE7', '#166534', '#86EFAC'), 'media': ('#FCE7F3', '#9D174D', '#F9A8D4'),
        'combo': ('#FCE7F3', '#9D174D', '#F9A8D4'), 'normal': ('#FFFFFF', '#0F172A', '#CBD5E1'),
    },
    'dark': {
        'empty': ('#172033', '#64748B', '#334155'), 'trns': ('#1B2638', '#64748B', '#334155'),
        'layer': ('#312E81', '#DDD6FE', '#818CF8'), 'lighting': ('#78350F', '#FEF3C7', '#F59E0B'),
        'boot': ('#7F1D1D', '#FECACA', '#EF4444'), 'system': ('#0C4A6E', '#BAE6FD', '#38BDF8'),
        'media2': ('#14532D', '#D9F99D', '#4ADE80'), 'media': ('#831843', '#FBCFE8', '#F472B6'),
        'combo': ('#831843', '#FBCFE8', '#F472B6'), 'normal': ('#334155', '#F1F5F9', '#475569'),
    },
}


def key_colors(code):
    """(背景, 文字, 边框)，随当前主题变化"""
    pal = KEY_PALETTES.get(THEME, KEY_PALETTES['light'])
    if code == 0x0000:
        return pal['empty']
    if code == 0x0001:
        return pal['trns']
    if 0x5200 <= code <= 0x529F:
        return pal['layer']
    if 0x7E40 <= code <= 0x7E46:
        return pal['lighting']
    if code == 0x7C00:
        return pal['boot']
    if 0x00E0 <= code <= 0x00E7:
        return pal['system']
    if 0x00CD <= code <= 0x00DF:
        return pal['media2']
    if 0x00A5 <= code <= 0x00C2:
        return pal['media']
    if 0x0100 <= code <= 0x1FFF:
        return pal['combo']
    return pal['normal']


# 按键测试：按点击次数逐级加深的蓝色色阶（1 次最浅，6 次及以上最深）
TEST_RAMPS = {
    'light': [
        ('#DBEAFE', '#1E40AF', '#93C5FD'),
        ('#BFDBFE', '#1E3A8A', '#60A5FA'),
        ('#93C5FD', '#1E3A8A', '#3B82F6'),
        ('#60A5FA', '#FFFFFF', '#3B82F6'),
        ('#3B82F6', '#FFFFFF', '#1D4ED8'),
        ('#1D4ED8', '#FFFFFF', '#1E3A8A'),
    ],
    'dark': [
        ('#1E3A5F', '#DBEAFE', '#60A5FA'),
        ('#1E3A8A', '#DBEAFE', '#93C5FD'),
        ('#1E40AF', '#EFF6FF', '#93C5FD'),
        ('#1D4ED8', '#FFFFFF', '#BFDBFE'),
        ('#2563EB', '#FFFFFF', '#DBEAFE'),
        ('#3B82F6', '#FFFFFF', '#EFF6FF'),
    ],
}


def test_key_colors(count):
    """按键测试用：按点击次数返回 (背景, 文字, 边框)"""
    ramp = TEST_RAMPS.get(THEME, TEST_RAMPS['light'])
    idx = max(0, min(len(ramp) - 1, int(count) - 1))
    return ramp[idx]


# ---------------------------------------------------------------- 灯光配置（键盘 EEPROM 中的灯光状态）
LIGHT_DEFAULT = {'enabled': True, 'level': 6, 'group': 0, 'mode': 0, 'reaction': 0, 'tempo': 0}
LIGHT_MODES = [
    ('常亮', '稳定长亮，不闪不跳'),
    ('柔和呼吸', '平滑的呼吸渐亮渐暗'),
    ('双心跳', '两下短促脉冲，像心跳'),
    ('涟漪', '连续几圈渐弱的脉冲'),
]
LIGHT_REACTIONS = [
    ('轻触即亮', '按住按键时亮，松开熄灭'),
    ('余辉渐暗', '按下全亮，松手后慢慢变暗'),
    ('蓄力叠加', '连按会越来越亮，停下渐暗'),
    ('反相', '平时常亮，按键时熄灭一下'),
    ('空闲呼吸', '一段时间不按才慢慢呼吸'),
    ('单次强调', '每按一下播放一段灯语'),
]
LIGHT_TEMPOS = [('慢', 2), ('中', 0), ('快', 1)]     # (名称, 固件 tempo 值)


def normalize_light(data):
    """把任意灯光配置整理成合法字典（字段：enabled/level/group/mode/reaction/tempo）"""
    out = dict(LIGHT_DEFAULT)
    if not isinstance(data, dict):
        return out
    try:
        if 'enabled' in data:
            out['enabled'] = bool(data.get('enabled'))
        lv = data.get('level')
        if isinstance(lv, int) and not isinstance(lv, bool) and 1 <= lv <= 6:
            out['level'] = lv
        gp = data.get('group')
        if isinstance(gp, int) and not isinstance(gp, bool) and gp in (0, 1):
            out['group'] = gp
        md = data.get('mode')
        if isinstance(md, int) and not isinstance(md, bool) and 0 <= md < len(LIGHT_MODES):
            out['mode'] = md
        rc = data.get('reaction')
        if isinstance(rc, int) and not isinstance(rc, bool) and 0 <= rc < len(LIGHT_REACTIONS):
            out['reaction'] = rc
        tp = data.get('tempo')
        if isinstance(tp, int) and not isinstance(tp, bool) and 0 <= tp <= 2:
            out['tempo'] = tp
    except Exception:
        pass
    return out


# 键盘捕获：Windows 虚拟键码 -> QMK 键码
VK_TO_QMK = {
    0x08: 0x002A, 0x09: 0x002B, 0x0D: 0x0028, 0x13: 0x0048, 0x14: 0x0039, 0x1B: 0x0029, 0x20: 0x002C,
    0x21: 0x004B, 0x22: 0x004E, 0x23: 0x004D, 0x24: 0x004A, 0x25: 0x0050, 0x26: 0x0052, 0x27: 0x004F, 0x28: 0x0051,
    0x2C: 0x0046, 0x2D: 0x0049, 0x2E: 0x004C, 0x2F: 0x007E, 0x5B: 0x00E3, 0x5C: 0x00E7, 0x5D: 0x0065, 0x5F: 0x00A6,
    0x6A: 0x0055, 0x6B: 0x0057, 0x6D: 0x0056, 0x6E: 0x0063, 0x6F: 0x0054, 0x90: 0x0053, 0x91: 0x0047,
    0xA0: 0x00E1, 0xA1: 0x00E5, 0xA2: 0x00E0, 0xA3: 0x00E4, 0xA4: 0x00E2, 0xA5: 0x00E6,
    0xAD: 0x00A8, 0xAE: 0x00AA, 0xAF: 0x00A9, 0xB0: 0x00AB, 0xB1: 0x00AC, 0xB2: 0x00AD, 0xB3: 0x00AE,
    0xA6: 0x00B6, 0xA7: 0x00B7, 0xA8: 0x00B9, 0xA9: 0x00B8, 0xAA: 0x00B4, 0xAB: 0x00BA, 0xAC: 0x00B5,
    0xB4: 0x00B1, 0xB7: 0x00B2,
    0xBA: 0x0033, 0xBB: 0x002E, 0xBC: 0x0036, 0xBD: 0x002D, 0xBE: 0x0037, 0xBF: 0x0038, 0xC0: 0x0035,
    0xDB: 0x002F, 0xDC: 0x0031, 0xDD: 0x0030, 0xDE: 0x0034, 0xE2: 0x0064,
    0x10: 0x00E1, 0x11: 0x00E0, 0x12: 0x00E2,
}
for _i in range(26):
    VK_TO_QMK[0x41 + _i] = 0x04 + _i
for _i in range(10):
    VK_TO_QMK[0x30 + _i] = 0x27 if _i == 0 else 0x1E + (_i - 1)
for _i in range(12):
    VK_TO_QMK[0x70 + _i] = 0x3A + _i
for _i in range(12):
    VK_TO_QMK[0x7C + _i] = 0x68 + _i
VK_TO_QMK[0x60] = 0x62
for _i in range(1, 10):
    VK_TO_QMK[0x60 + _i] = 0x59 + (_i - 1)


# ---------------------------------------------------------------- 默认配置
DEFAULT_LAYER0 = [
    0x0029, 0x001E, 0x001F, 0x0020, 0x0021, 0x0022, 0x0023, 0x0024, 0x0025, 0x0026,
    0x0027, 0x002D, 0x002E, 0x002A, 0x0035, 0x002B, 0x0014, 0x001A, 0x0008, 0x0015,
    0x0017, 0x001C, 0x0018, 0x000C, 0x0012, 0x0013, 0x002F, 0x0030, 0x0031, 0x0039,
    0x0004, 0x0016, 0x0007, 0x0009, 0x000A, 0x000B, 0x000D, 0x000E, 0x000F, 0x0033,
    0x0034, 0x004C, 0x0028, 0x00E1, 0x0000, 0x001D, 0x001B, 0x0006, 0x0019, 0x0005,
    0x0011, 0x0010, 0x0036, 0x0037, 0x0038, 0x00E5, 0x0052, 0x004D, 0x00E0, 0x00E3,
    0x00E2, 0x002C, 0x5221, 0x0065, 0x0050, 0x0051, 0x004F,
]
DEFAULT_LAYER1 = [
    0x7C00, 0x003A, 0x003B, 0x003C, 0x003D, 0x003E, 0x003F, 0x0040, 0x0041, 0x0042,
    0x0043, 0x0044, 0x0045, 0x0068, 0x0069, 0x0000, 0x00D9, 0x0052, 0x00DA, 0x002A,
    0x004A, 0x00B2, 0x0000, 0x0049, 0x0000, 0x0046, 0x0047, 0x0048, 0x004C, 0x0000,
    0x0050, 0x0051, 0x004F, 0x004C, 0x004D, 0x004E, 0x0000, 0x7E46, 0x7E40, 0x004A,
    0x004B, 0x0049, 0x0028, 0x00E1, 0x0000, 0x7E45, 0x0065, 0x0000, 0x7E41, 0x7E42,
    0x00AA, 0x00A9, 0x00A8, 0x004D, 0x004E, 0x00E5, 0x7E43, 0x004D, 0x00E0, 0x00E3,
    0x00E2, 0x002C, 0x5221, 0x0065, 0x004A, 0x7E44, 0x004D,
]


DEFAULT_LAYER_NAMES = ['基础层', 'Fn 层', '第 3 层', '第 4 层', '第 5 层', '第 6 层']


def default_config():
    layers = [list(DEFAULT_LAYER0), list(DEFAULT_LAYER1)]
    layers += [[0x0001] * 67 for _ in range(LAYERS - 2)]
    return {'version': 1, 'layout': '65key', 'layers': layers, 'layer_names': list(DEFAULT_LAYER_NAMES),
            'light': dict(LIGHT_DEFAULT)}


def normalize_config(data):
    try:
        if not isinstance(data, dict):
            return None
        layout = data.get('layout', '65key')
        if layout not in PRESET_FLAGS:
            layout = '65key'
        src_layers = data.get('layers')
        if not isinstance(src_layers, list) or len(src_layers) < 2:
            return None
        out = []
        for L in range(LAYERS):
            src = src_layers[L] if L < len(src_layers) and isinstance(src_layers[L], list) else [0x0001] * 67
            row = []
            for i in range(67):
                v = src[i] if i < len(src) else 0x0001
                if not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > 0xFFFF:
                    v = 0x0001
                row.append(v)
            out.append(row)
        src_names = data.get('layer_names')
        names = []
        for i in range(LAYERS):
            nm = src_names[i] if isinstance(src_names, list) and i < len(src_names) and isinstance(src_names[i], str) else ''
            nm = nm.strip().replace('\n', ' ').replace('\r', ' ')[:12]
            if not nm:
                nm = DEFAULT_LAYER_NAMES[i]
            names.append(nm)
        return {'version': 1, 'layout': layout, 'layers': out, 'layer_names': names,
                'light': normalize_light(data.get('light'))}
    except Exception:
        return None


# ---------------------------------------------------------------- HEX 处理
def parse_ihex(text):
    img = bytearray(b'\xff' * FLASH_SIZE)
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith(':'):
            continue
        try:
            raw = bytes.fromhex(line[1:])
        except ValueError:
            continue
        if len(raw) < 5 or (sum(raw) & 0xFF) != 0:
            continue
        n, addr, typ = raw[0], (raw[1] << 8) | raw[2], raw[3]
        if typ == 0 and len(raw) >= 5 + n:
            if addr + n <= len(img):
                img[addr:addr + n] = raw[4:4 + n]
        elif typ == 1:
            break
    return bytes(img)


def write_ihex(img, path):
    lines = []
    for addr in range(0, len(img), 16):
        chunk = img[addr:addr + 16]
        rec = bytes([len(chunk), (addr >> 8) & 0xFF, addr & 0xFF, 0]) + chunk
        chk = (-sum(rec)) & 0xFF
        lines.append(':' + (rec + bytes([chk])).hex().upper())
    lines.append(':00000001FF')
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def load_base():
    with open(BASE_HEX, 'r', encoding='ascii') as f:
        text = f.read()
    img = parse_ihex(text)
    if len(img) != FLASH_SIZE:
        raise ValueError('base.hex 大小不正确')
    return img


def build_image(cfg, base_img):
    """把配置写入 base.hex 的键位表，返回整片镜像（0x7000 字节）"""
    img = bytearray(base_img)
    present = {s[0] for s in layout_geometry(cfg['layout'])}
    for L in range(LAYERS):
        row = [0] * MATRIX_SIZE
        for slot, (r, c) in SLOT_MATRIX.items():
            if slot in present:
                row[r * COLS + c] = cfg['layers'][L][slot] & 0xFFFF
        struct.pack_into('<%dH' % MATRIX_SIZE, img, KEYMAP_OFFSET + L * MATRIX_SIZE * 2, *row)
    return bytes(img)


# ---------------------------------------------------------------- 窗口 / 状态辅助
GEOM_RE = re.compile(r'^(\d+)x(\d+)([+-]\d+)([+-]\d+)$')


def work_area(root=None):
    """主屏可用区域 (left, top, right, bottom)，已扣除任务栏"""
    try:
        rect = wt.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            if rect.right > rect.left and rect.bottom > rect.top:
                return rect.left, rect.top, rect.right, rect.bottom
    except Exception:
        pass
    try:
        w = root.winfo_screenwidth() if root is not None else 1920
        h = root.winfo_screenheight() if root is not None else 1080
    except Exception:
        w, h = 1920, 1080
    return 0, 0, w, max(400, h - 48)


def load_json_file(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def save_json_file(path, data):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        return True
    except Exception:
        return False


def load_flash_snapshot():
    """读取上次成功烧录的键位快照；文件不存在或内容不对返回 None"""
    data = load_json_file(FLASH_SNAPSHOT_PATH)
    if not isinstance(data, dict):
        return None
    layout = data.get('layout')
    if layout not in PRESET_FLAGS:
        return None
    layers = data.get('layers')
    if not isinstance(layers, list) or len(layers) < LAYERS:
        return None
    out = []
    for L in range(LAYERS):
        src = layers[L]
        if not isinstance(src, list) or len(src) < 67:
            return None
        row = []
        for i in range(67):
            v = src[i]
            if not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > 0xFFFF:
                return None
            row.append(v)
        out.append(row)
    t = data.get('time', 0)
    if not isinstance(t, (int, float)):
        t = 0
    return {'time': t, 'layout': layout, 'layers': out}


def snapshot_from_image(img, layout):
    """从固件镜像中读出键位表，生成快照（不存在的位置固件里写的是 KC_NO=0）"""
    layers = []
    present = set(s[0] for s in layout_geometry(layout))
    for L in range(LAYERS):
        vals = struct.unpack_from('<%dH' % MATRIX_SIZE, img, KEYMAP_OFFSET + L * MATRIX_SIZE * 2)
        row = [0x0000] * 67
        for slot, (r, c) in SLOT_MATRIX.items():
            if slot in present:
                row[slot] = vals[r * COLS + c]
        layers.append(row)
    return {'time': 0, 'layout': layout, 'layers': layers}


def make_flash_snapshot(cfg):
    """把将要烧录的配置整理成快照；当前配列下不存在的键在固件里是 0，统一记为 0"""
    present = set(s[0] for s in layout_geometry(cfg['layout']))
    layers = []
    for L in range(LAYERS):
        row = [0x0000] * 67
        for s in present:
            row[s] = cfg['layers'][L][s]
        layers.append(row)
    return {'time': time.time(), 'layout': cfg['layout'], 'layers': layers}


def sync_diff_count(cfg, snap, count_layout=True):
    """当前配置与键盘里已知键位相差多少处；没有键盘快照返回 None"""
    if not snap:
        return None
    n = 0
    if count_layout and cfg.get('layout') != snap.get('layout'):
        n += 1
    present = set(s[0] for s in layout_geometry(cfg['layout'])) | set(s[0] for s in layout_geometry(snap['layout']))
    for L in range(LAYERS):
        a = cfg['layers'][L]
        b = snap['layers'][L]
        for s in present:
            if a[s] != b[s]:
                n += 1
    return n


def live_diff_entries(cfg, snap):
    """计算需要通过 raw HID 实时写入键盘的键位列表 [(layer,row,col,keycode), ...]

    返回 (entries, present_slots)。比较当前配列与快照配列实际存在位置的并集；
    没有快照时写入当前配列下全部键位。
    """
    if snap is None:
        present = set(s[0] for s in layout_geometry(cfg['layout']))
        entries = []
        for L in range(LAYERS):
            for s in sorted(present):
                r, c = SLOT_MATRIX[s]
                entries.append((L, r, c, cfg['layers'][L][s]))
        return entries, present
    present = set(s[0] for s in layout_geometry(cfg['layout'])) | set(s[0] for s in layout_geometry(snap['layout']))
    entries = []
    for L in range(LAYERS):
        a = cfg['layers'][L]
        b = snap['layers'][L]
        for s in sorted(present):
            if a[s] != b[s]:
                r, c = SLOT_MATRIX[s]
                entries.append((L, r, c, a[s]))
    return entries, present


# ---------------------------------------------------------------- 层入口检查
LAYER_KEY_BASES = ((0x5220, 'MO'), (0x5260, 'TG'), (0x5200, 'TO'), (0x5280, 'OSL'), (0x5240, 'DF'))


def layer_key_info(code):
    """若是切层键返回 (类型, 目标层号)，否则 None"""
    base = code & 0xFFE0
    for b, kind in LAYER_KEY_BASES:
        if base == b:
            return kind, code & 0x1F
    return None


def check_layers(cfg):
    """检查层级入口，返回 (trapped, unreachable)

    trapped: 能进去但进去后没有任何键能回基础层（烧录前应修复），
             每项 {'layer', 'label', 'reasons': [...], 'fix': {slot: new_code} 或 None}
    unreachable: 设了键位却没有任何键能进入的层（仅提示）
    """
    present = sorted(s[0] for s in layout_geometry(cfg['layout']))
    layers = cfg['layers']
    names = list(cfg.get('layer_names') or DEFAULT_LAYER_NAMES)

    def nm(i):
        return names[i] if 0 <= i < len(names) and names[i] else DEFAULT_LAYER_NAMES[i]

    def effective(layer, slot):
        v = layers[layer][slot]
        if v == 0x0001 and layer != 0:
            return layers[0][slot]
        return v

    # 从基础层出发，计算哪些层能被进入（考虑透明键落到基础层）
    reachable = {0}
    changed = True
    while changed:
        changed = False
        for M in list(reachable):
            for slot in present:
                info = layer_key_info(effective(M, slot))
                if info and 0 <= info[1] < LAYERS and info[1] not in reachable:
                    reachable.add(info[1])
                    changed = True

    trapped, unreachable = [], []
    for L in range(1, LAYERS):
        nonempty = any(layers[L][s] not in (0x0000, 0x0001) for s in present)
        if L not in reachable:
            if nonempty:
                if nm(L) == DEFAULT_LAYER_NAMES[L]:
                    msg = '第 %d 层已经设了键位，但没有任何键能进入这一层。' % (L + 1)
                else:
                    msg = '「%s」（第 %d 层）已经设了键位，但没有任何键能进入这一层。' % (nm(L), L + 1)
                unreachable.append({'layer': L, 'message': msg})
            continue

        entries = []
        for M in sorted(reachable):
            for slot in present:
                info = layer_key_info(effective(M, slot))
                if info and info[1] == L and info[0] in ('TG', 'TO', 'DF'):
                    entries.append((M, slot, info[0]))
        tg_to = [e for e in entries if e[2] in ('TG', 'TO')]
        has_df = any(e[2] == 'DF' for e in entries)
        if not tg_to and not has_df:
            continue  # 只有 MO / OSL 这类临时入口，松手即回，不会困住

        fix = {}

        def exit_ok():
            for slot in present:
                v = fix.get(slot, layers[L][slot])
                if v == 0x0001:
                    v = layers[0][slot]
                info = layer_key_info(v)
                if not info:
                    continue
                kind, n = info
                if tg_to and ((kind == 'TG' and n == L) or (kind == 'TO' and n != L)):
                    return True
                if has_df and kind == 'DF' and n != L:
                    return True
            return False

        reasons = []
        if tg_to and not exit_ok():
            # 最常见：入口 TG(L) 的同一位置在本层被设成了空键（×），挡住了退出
            blocked = None
            for M, slot, kind in tg_to:
                if kind == 'TG' and layers[L][slot] == 0x0000:
                    blocked = slot
                    break
            if blocked is not None:
                fix[blocked] = 0x0001
                if exit_ok():
                    reasons.append('「%s」的 %s 位置现在是空键（×），挡住了基础层的 TG(%d)，进去后按不回来 → 恢复为透明（▽）'
                                   % (nm(L), LEGENDS[blocked], L))
                else:
                    fix.pop(blocked, None)
            if not exit_ok():
                cands = [s for s in present if s not in fix and layers[L][s] == 0x0000]
                if not cands:
                    cands = [s for s in present if s not in fix and layers[L][s] == 0x0001]
                if cands:
                    slot = cands[0]
                    fix[slot] = 0x5200
                    reasons.append('「%s」没有能回到基础层的键 → 在 %s 位置添加 TO(0)（按一下直接回基础层）'
                                   % (nm(L), LEGENDS[slot]))
                elif not reasons:
                    reasons.append('「%s」进去后没有能回到基础层的键 → 请在本层给某个键设 TO(0)（直达基础层）' % nm(L))
        if has_df and not exit_ok():
            cands = [s for s in present if s not in fix and layers[L][s] == 0x0000]
            if not cands:
                cands = [s for s in present if s not in fix and layers[L][s] == 0x0001]
            if cands:
                slot = cands[0]
                fix[slot] = 0x5240
                reasons.append('「%s」没有能切回其它默认层的键 → 在 %s 位置添加 DF(0)' % (nm(L), LEGENDS[slot]))
            elif not reasons:
                reasons.append('「%s」没有能切回其它默认层的键 → 请在本层给某个键设 DF(0)' % nm(L))

        if reasons:
            trapped.append({'layer': L, 'label': '「%s」（第 %d 层）' % (nm(L), L + 1),
                            'reasons': reasons, 'fix': fix or None, 'has_fix': bool(fix)})
    return trapped, unreachable


# ---------------------------------------------------------------- USB 状态检测
class _SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('ClassGuid', ctypes.c_byte * 16), ('DevInst', wt.DWORD), ('Reserved', ctypes.c_void_p)]


_SETUPAPI = None


def _get_setupapi():
    api = ctypes.WinDLL('setupapi', use_last_error=True)
    api.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    api.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD]
    api.SetupDiEnumDeviceInfo.argtypes = [ctypes.c_void_p, wt.DWORD, ctypes.POINTER(_SP_DEVINFO_DATA)]
    api.SetupDiEnumDeviceInfo.restype = wt.BOOL
    api.SetupDiGetDeviceRegistryPropertyW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_SP_DEVINFO_DATA), wt.DWORD,
                                                      ctypes.POINTER(wt.DWORD), ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
    api.SetupDiGetDeviceRegistryPropertyW.restype = wt.BOOL
    api.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    return api


def usb_status():
    """返回 'dfu'（烧录模式）/ 'kbd'（正常连接）/ 'none'"""
    global _SETUPAPI
    try:
        if _SETUPAPI is None:
            _SETUPAPI = _get_setupapi()
        api = _SETUPAPI
        h = api.SetupDiGetClassDevsW(None, None, None, 0x2 | 0x4)
        if not h:
            return 'none'
        dfu = kbd = False
        i = 0
        while True:
            d = _SP_DEVINFO_DATA()
            d.cbSize = ctypes.sizeof(_SP_DEVINFO_DATA)
            if not api.SetupDiEnumDeviceInfo(h, i, ctypes.byref(d)):
                break
            i += 1
            buf = ctypes.create_unicode_buffer(1024)
            req = wt.DWORD(0)
            rt = wt.DWORD(0)
            if api.SetupDiGetDeviceRegistryPropertyW(h, ctypes.byref(d), 1, ctypes.byref(rt), buf,
                                                    ctypes.sizeof(buf), ctypes.byref(req)):
                s = ctypes.string_at(buf, req.value).decode('utf-16le', 'ignore')
                if 'VID_03EB&PID_2FF4' in s:
                    dfu = True
                if 'VID_7844&PID_6060' in s:
                    kbd = True
            if dfu and kbd:
                break
        api.SetupDiDestroyDeviceInfoList(h)
        if dfu:
            return 'dfu'
        return 'kbd' if kbd else 'none'
    except Exception:
        return 'none'


def run_dfu(args, timeout=90):
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return subprocess.run([DFU_PROG, 'atmega32u4'] + args, cwd=TOOLS_DIR, capture_output=True, text=True,
                          timeout=timeout, creationflags=0x08000000, startupinfo=si)


# ---------------------------------------------------------------- QMK raw HID 层级同步
# 固件通过 raw HID（usage page 0xFF60 / usage 0x61，32 字节报告）上报当前层级：
#   键盘 -> 电脑  58 D6 01 <最高活动层> <layer_state 4 字节>
#   电脑 -> 键盘  58 D6 02 ...（查询）
class _GUID(ctypes.Structure):
    _fields_ = [('Data1', wt.DWORD), ('Data2', wt.WORD), ('Data3', wt.WORD), ('Data4', ctypes.c_ubyte * 8)]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('InterfaceClassGuid', ctypes.c_byte * 16), ('Flags', wt.DWORD),
                ('Reserved', ctypes.c_void_p)]


class _HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [('Size', wt.ULONG), ('VendorID', wt.USHORT), ('ProductID', wt.USHORT), ('VersionNumber', wt.USHORT)]


class _OVERLAPPED(ctypes.Structure):
    _fields_ = [('Internal', ctypes.c_void_p), ('InternalHigh', ctypes.c_void_p), ('Offset', wt.DWORD),
                ('OffsetHigh', wt.DWORD), ('hEvent', ctypes.c_void_p)]


_HID_API = None


def _hid_api():
    global _HID_API
    if _HID_API is not None:
        return _HID_API
    hid = ctypes.WinDLL('hid', use_last_error=True)
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    sa = ctypes.WinDLL('setupapi', use_last_error=True)
    hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
    hid.HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDD_ATTRIBUTES)]
    hid.HidD_GetAttributes.restype = wt.BOOLEAN
    hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    hid.HidD_GetPreparsedData.restype = wt.BOOLEAN
    hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    hid.HidP_GetCaps.restype = ctypes.c_long
    sa.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    sa.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p, ctypes.c_void_p, wt.DWORD]
    sa.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_GUID), wt.DWORD,
                                               ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA)]
    sa.SetupDiEnumDeviceInterfaces.restype = wt.BOOL
    sa.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
                                                    ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
    sa.SetupDiGetDeviceInterfaceDetailW.restype = wt.BOOL
    sa.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    k32.CreateFileW.restype = ctypes.c_void_p
    k32.CreateFileW.argtypes = [ctypes.c_wchar_p, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD,
                                ctypes.c_void_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    k32.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
    k32.ReadFile.restype = wt.BOOL
    k32.WriteFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
    k32.WriteFile.restype = wt.BOOL
    k32.CancelIoEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k32.CancelIoEx.restype = wt.BOOL
    k32.CreateEventW.restype = ctypes.c_void_p
    k32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, ctypes.c_wchar_p]
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wt.DWORD]
    k32.WaitForSingleObject.restype = wt.DWORD
    k32.GetOverlappedResult.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wt.DWORD), wt.BOOL]
    k32.GetOverlappedResult.restype = wt.BOOL
    _HID_API = (hid, k32, sa)
    return _HID_API


def _find_raw_hid_path():
    """找到 XD60（7844:6060）的 raw HID 接口路径，找不到返回 None"""
    hid, k32, sa = _hid_api()
    guid = _GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    hdev = sa.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)  # PRESENT | DEVICEINTERFACE
    if not hdev:
        return None
    found = None
    try:
        i = 0
        while True:
            ifd = _SP_DEVICE_INTERFACE_DATA()
            ifd.cbSize = ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA)
            if not sa.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(guid), i, ctypes.byref(ifd)):
                break
            i += 1
            req = wt.DWORD(0)
            sa.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(ifd), None, 0, ctypes.byref(req), None)
            if req.value <= 0:
                continue
            buf = ctypes.create_string_buffer(req.value)
            ctypes.c_uint32.from_buffer(buf).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not sa.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(ifd), buf, req.value, ctypes.byref(req), None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            h = k32.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)
            if not h or h == ctypes.c_void_p(-1).value:
                continue
            try:
                attr = _HIDD_ATTRIBUTES()
                attr.Size = ctypes.sizeof(_HIDD_ATTRIBUTES)
                if not hid.HidD_GetAttributes(h, ctypes.byref(attr)):
                    continue
                if attr.VendorID != 0x7844 or attr.ProductID != 0x6060:
                    continue
                pp = ctypes.c_void_p()
                if not hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                    continue
                caps = ctypes.create_string_buffer(256)
                st = hid.HidP_GetCaps(pp, caps)
                hid.HidD_FreePreparsedData(pp)
                if st != 0x00110000:  # HIDP_STATUS_SUCCESS
                    continue
                usage, usage_page = struct.unpack_from('<HH', caps.raw, 0)
                if usage_page == 0xFF60 and usage == 0x61:
                    found = path
                    break
            finally:
                k32.CloseHandle(h)
    except Exception:
        pass
    finally:
        sa.SetupDiDestroyDeviceInfoList(hdev)
    return found


def _open_raw_hid():
    """打开 XD60 raw HID 接口（重叠 I/O，读写可带超时，旧固件不回应也不会卡死）"""
    hid, k32, sa = _hid_api()
    path = _find_raw_hid_path()
    if not path:
        return None
    h = k32.CreateFileW(path, 0xC0000000, 3, None, 3, 0x40000000, None)  # FILE_FLAG_OVERLAPPED
    if not h or h == ctypes.c_void_p(-1).value:
        return None
    return h


def _hid_read_timeout(h, size=33, timeout_ms=300):
    """从 raw HID 读一帧（重叠 I/O，超时返回 None）"""
    hid, k32, sa = _hid_api()
    ov = _OVERLAPPED()
    ev = k32.CreateEventW(None, True, False, None)
    if not ev:
        return None
    ov.hEvent = ev
    buf = ctypes.create_string_buffer(size)
    n = wt.DWORD(0)
    got = None
    try:
        ok = k32.ReadFile(h, buf, size, ctypes.byref(n), ctypes.byref(ov))
        if ok:
            got = buf.raw[:n.value]
        elif ctypes.get_last_error() == 997:  # ERROR_IO_PENDING
            if k32.WaitForSingleObject(ev, max(1, int(timeout_ms))) == 0:
                if k32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(n), False):
                    got = buf.raw[:n.value]
            else:
                k32.CancelIoEx(h, ctypes.byref(ov))
                k32.WaitForSingleObject(ev, 80)
    except Exception:
        got = None
    finally:
        k32.CloseHandle(ev)
    return got


def _hid_write_timeout(h, data, timeout_ms=300):
    """向 raw HID 写一帧（重叠 I/O，超时返回 False）"""
    hid, k32, sa = _hid_api()
    ov = _OVERLAPPED()
    ev = k32.CreateEventW(None, True, False, None)
    if not ev:
        return False
    ov.hEvent = ev
    payload = bytes(data)
    cbuf = ctypes.create_string_buffer(payload, len(payload))
    n = wt.DWORD(0)
    ok_out = False
    try:
        ok = k32.WriteFile(h, cbuf, len(payload), ctypes.byref(n), ctypes.byref(ov))
        if ok:
            ok_out = n.value > 0
        elif ctypes.get_last_error() == 997:
            if k32.WaitForSingleObject(ev, max(1, int(timeout_ms))) == 0:
                if k32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(n), False):
                    ok_out = n.value > 0
            else:
                k32.CancelIoEx(h, ctypes.byref(ov))
                k32.WaitForSingleObject(ev, 80)
    except Exception:
        ok_out = False
    finally:
        k32.CloseHandle(ev)
    return ok_out


def _extract_report(data):
    """从 HID 读到的原始数据里找到 58 D6 开头的报告体，返回从 0x58 起的内容（含可能的报告 ID 前缀偏移 0 或 1）"""
    if not data:
        return None
    for off in (0, 1):
        if len(data) >= off + 3 and data[off] == 0x58 and data[off + 1] == 0xD6:
            return data[off:]
    return None


def _parse_layer_report(data):
    rep = _extract_report(data)
    if rep and len(rep) >= 4 and rep[2] == 0x01:
        return rep[3]
    return None


def _parse_key_events_report(data):
    """解析 58 D6 07 <count> <event...>：event = ((row*COLS+col)<<1) | 按下?1:0"""
    rep = _extract_report(data)
    if not rep or len(rep) < 4 or rep[2] != 0x07:
        return None
    n = rep[3]
    out = []
    for i in range(min(n, 28)):
        if 4 + i >= len(rep):
            break
        v = rep[4 + i]
        r, c = divmod(v >> 1, COLS)
        if 0 <= r < ROWS and 0 <= c < COLS:
            out.append((r, c, bool(v & 1)))
    return out


class LayerSync(threading.Thread):
    """后台线程：独占 raw HID 接口，负责当前层上报 / 按键测试事件轮询 / 键位表回读

    回调 on_event(kind, value)：
      'conn'     True / False
      'caps'     {'proto','layers','rows','cols','flags'} 或 None（旧固件）
      'layer'    当前最高活动层号
      'keys'     [(row, col, pressed), ...]          按键测试事件
      'keymap'   bytes（键盘键位表）或 None            回读结果
      'live'     (meta, ok, count)                   实时写入结果
      'light'    {'enabled','level','group','mode','reaction','tempo'} 或 None   读取灯光配置
      'light_set' (state, ok)                        写入灯光配置结果
      'testfail' True                                键盘不响应按键测试（多半是旧固件）
    """

    def __init__(self, on_event):
        super().__init__(daemon=True)
        self.on_event = on_event
        self.stop_flag = False
        self._evt = threading.Event()
        self._cmd_q = queue.Queue()
        self._test = False
        self._write_len = None

    def stop(self):
        self.stop_flag = True
        self._evt.set()

    def set_test_mode(self, on):
        self._test = bool(on)
        self._evt.set()

    def request_keymap(self):
        self._cmd_q.put('keymap')
        self._evt.set()

    def request_live_write(self, writes, meta=None):
        """把一批键位实时写入键盘 EEPROM；writes = [(layer,row,col,keycode), ...]"""
        self._cmd_q.put(('live', meta, list(writes)))
        self._evt.set()

    def request_light_get(self):
        """读取键盘当前的灯光配置"""
        self._cmd_q.put(('light_get',))
        self._evt.set()

    def request_light_set(self, state):
        """把灯光配置写入键盘（EEPROM 持久化）"""
        self._cmd_q.put(('light_set', dict(state)))
        self._evt.set()

    def _wait_report(self, h, want_type, timeout_ms=500):
        """读一帧回复；跳过类型不符的主动上报（例如切层时的 0x01 层级报告），直到等到想要的回复或超时"""
        deadline = time.time() + timeout_ms / 1000.0
        while True:
            remain = int((deadline - time.time()) * 1000)
            if remain <= 0:
                return None
            rep = _extract_report(_hid_read_timeout(h, 33, max(10, remain)))
            if rep is None:
                return None
            if len(rep) >= 3 and rep[2] == want_type:
                return rep

    def _request_caps(self, h, timeout_ms=250):
        """查询固件能力：58 D6 03 -> 58 D6 04 <proto> <layers> <rows> <cols> <flags>"""
        if not self._send_cmd(h, bytes([0x58, 0xD6, 0x03]), timeout_ms):
            return None
        rep = self._wait_report(h, 0x04, timeout_ms)
        if rep and len(rep) >= 8:
            return {'proto': rep[3], 'layers': rep[4], 'rows': rep[5], 'cols': rep[6], 'flags': rep[7]}
        return None

    def _write_keys(self, h, writes):
        """实时写入键位：58 D6 0A <layer> <row> <col> <kc_lo> <kc_hi> -> 58 D6 0A <ok>"""
        for item in writes:
            try:
                layer, row, col, kc = item
            except Exception:
                return False
            payload = bytes([0x58, 0xD6, 0x0A, layer & 0xFF, row & 0xFF, col & 0xFF, kc & 0xFF, (kc >> 8) & 0xFF])
            if not self._send_cmd(h, payload, 300):
                return False
            rep = self._wait_report(h, 0x0A, 500)
            if not rep or len(rep) < 4 or rep[3] != 1:
                return False
        return True

    def _send_cmd(self, h, payload, timeout_ms=250):
        """写一条命令；Windows raw HID 输出报告通常要先补 1 字节报告 ID（共 33 字节），也兼容 32 字节"""
        sizes = [self._write_len] if self._write_len else [33, 32]
        for size in sizes:
            if size == 33:
                buf = b'\x00' + payload + bytes(32 - len(payload))
            else:
                buf = payload + bytes(32 - len(payload))
            if _hid_write_timeout(h, buf, timeout_ms):
                self._write_len = size
                return True
        return False

    def _request_layer(self, h, timeout_ms=250):
        if not self._send_cmd(h, bytes([0x58, 0xD6, 0x02]), timeout_ms):
            return None
        rep = self._wait_report(h, 0x01, timeout_ms)
        if rep and len(rep) >= 4:
            return rep[3]
        return None

    def _read_keymap(self, h):
        """逐块读取键盘里的键位表（每块 24 字节；6 层共 840 字节）"""
        total = None
        out = bytearray()
        off = 0
        while off <= 4096:
            payload = bytes([0x58, 0xD6, 0x05, off & 0xFF, (off >> 8) & 0xFF])
            if not self._send_cmd(h, payload, 300):
                return None
            rep = self._wait_report(h, 0x06, 500)
            if not rep or len(rep) < 7:
                return None
            r_off = rep[3] | (rep[4] << 8)
            r_total = rep[5] | (rep[6] << 8)
            if r_off != off or r_total <= 0 or r_total > 4096:
                return None
            chunk = rep[7:7 + 24]
            need = min(24, r_total - off)
            if len(chunk) < need:
                return None
            out.extend(chunk[:need])
            off += 24
            if off >= r_total:
                total = r_total
                break
        if total is None:
            return None
        return bytes(out[:total])

    def _read_light(self, h):
        """读取灯光状态：58 D6 0B -> 58 D6 0C <enabled> <level> <group> <mode> <reaction> <tempo>"""
        if not self._send_cmd(h, bytes([0x58, 0xD6, 0x0B]), 300):
            return None
        rep = self._wait_report(h, 0x0C, 500)
        if not rep or len(rep) < 9:
            return None
        return {'enabled': bool(rep[3]), 'level': rep[4], 'group': rep[5],
                'mode': rep[6], 'reaction': rep[7], 'tempo': rep[8]}

    def _write_light(self, h, state):
        """写入灯光状态：58 D6 0D <enabled> <level> <group> <mode> <reaction> <tempo> -> 58 D6 0D <ok>"""
        try:
            st = normalize_light(state)
            payload = bytes([0x58, 0xD6, 0x0D, 1 if st['enabled'] else 0, st['level'], st['group'],
                             st['mode'], st['reaction'], st['tempo']])
        except Exception:
            return False
        if not self._send_cmd(h, payload, 400):
            return False
        rep = self._wait_report(h, 0x0D, 700)
        return bool(rep and len(rep) >= 4 and rep[3] == 1)

    def _poll_events(self, h, timeout_ms=120):
        """按键测试：取一次矩阵事件队列（键盘总会有回复；旧固件没有这条命令会超时返回 None）"""
        if not self._send_cmd(h, bytes([0x58, 0xD6, 0x08]), timeout_ms):
            return None
        rep = self._wait_report(h, 0x07, timeout_ms)
        if not rep or len(rep) < 4:
            return None
        return _parse_key_events_report(rep) or []

    def _clear_events(self, h):
        self._send_cmd(h, bytes([0x58, 0xD6, 0x09]), 200)

    def run(self):
        k32 = _hid_api()[1]
        while not self.stop_flag:
            h = _open_raw_hid()
            if not h:
                self.on_event('conn', False)
                self._evt.wait(1.0)
                self._evt.clear()
                continue
            self.on_event('conn', True)
            self._write_len = None
            caps = self._request_caps(h, 250)
            self.on_event('caps', caps)
            test_active = False
            poll_fail = 0
            layer_fail = 0
            layer_tick = 0
            while not self.stop_flag:
                self._evt.clear()
                # 1) 处理队列中的回读 / 实时写入请求（优先）
                try:
                    cmd = self._cmd_q.get_nowait()
                except queue.Empty:
                    cmd = None
                if cmd == 'keymap':
                    self.on_event('keymap', self._read_keymap(h))
                    continue
                if isinstance(cmd, tuple) and cmd and cmd[0] == 'live':
                    meta = cmd[1] if len(cmd) > 1 else None
                    writes = cmd[2] if len(cmd) > 2 else []
                    ok = self._write_keys(h, writes)
                    self.on_event('live', (meta, ok, len(writes)))
                    continue
                if isinstance(cmd, tuple) and cmd and cmd[0] == 'light_get':
                    self.on_event('light', self._read_light(h))
                    continue
                if isinstance(cmd, tuple) and cmd and cmd[0] == 'light_set':
                    state = cmd[1] if len(cmd) > 1 else None
                    ok = self._write_light(h, state) if isinstance(state, dict) else False
                    self.on_event('light_set', (state, ok))
                    continue
                # 2) 按键测试模式切换
                if self._test != test_active:
                    test_active = self._test
                    poll_fail = 0
                    layer_tick = 0
                    if test_active:
                        self._clear_events(h)
                # 3) 按键测试：高频轮询矩阵事件；否则每 0.35 秒查询一次当前层
                if test_active:
                    evs = self._poll_events(h, 120)
                    if evs is None:
                        poll_fail += 1
                        if poll_fail >= 3:
                            self._test = False
                            test_active = False
                            if self._request_layer(h, 250) is None:
                                break  # 连接断开
                            self.on_event('testfail', True)
                            continue
                    else:
                        poll_fail = 0
                        if evs:
                            self.on_event('keys', evs)
                    layer_tick += 1
                    if layer_tick >= 14:
                        layer_tick = 0
                        layer = self._request_layer(h, 200)
                        if layer is not None:
                            self.on_event('layer', layer)
                    self._evt.wait(0.032)
                else:
                    layer = self._request_layer(h, 250)
                    if layer is None:
                        layer_fail += 1
                        if layer_fail >= 3:
                            break
                    else:
                        layer_fail = 0
                        self.on_event('layer', layer)
                    self._evt.wait(0.35)
            try:
                k32.CancelIoEx(h, None)
            except Exception:
                pass
            try:
                k32.CloseHandle(h)
            except Exception:
                pass
            self.on_event('conn', False)
            if not self.stop_flag:
                self._evt.wait(0.5)
                self._evt.clear()


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [('vkCode', wt.DWORD), ('scanCode', wt.DWORD), ('flags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ctypes.c_void_p)]


# ---------------------------------------------------------------- 按键编辑侧栏（内嵌在主窗口中，不是弹窗）
class KeyEditor(object):
    """在主窗口右侧栏展开的按键编辑面板：按键捕获 / 层级入口 / 列表选择"""

    def __init__(self, parent, app, slot):
        import tkinter as tk
        from tkinter import ttk
        self.tk = tk
        self.ttk = ttk
        self.app = app
        self.slot = slot
        self.capturing = False
        self.hook = None
        self.hook_proc = None
        self._user32 = None
        self._esc_id = None
        self.frame = tk.Frame(parent, bg=BG)
        self._build()
        try:
            self._esc_id = self.app.root.bind('<Escape>', self._on_esc, add='+')
        except Exception:
            self._esc_id = None
        try:
            self.frame.after(80, self._focus)
        except Exception:
            pass

    def _focus(self):
        try:
            self.frame.focus_set()
        except Exception:
            pass

    def _on_esc(self, _e=None):
        if not self.capturing:
            self.on_cancel()
            return 'break'
        return None

    def _build(self):
        tk = self.tk
        app = self.app
        slot = self.slot
        r, c = SLOT_MATRIX[slot]
        body = self.frame

        head = tk.Frame(body, bg=BG)
        head.pack(fill='x')
        tk.Label(head, text='编辑按键：%s' % LEGENDS[slot], bg=BG, fg=TEXT, font=F(12, True)).pack(side='left')
        tk.Button(head, text='关闭', font=F(8), relief='flat', bg=BTN_BG, fg=TEXT2, activebackground=BTN_HOVER,
                  activeforeground=TEXT, padx=9, pady=2, cursor='hand2', bd=0, command=self.on_cancel).pack(side='right')
        tk.Label(body, text='矩阵 [%d,%d]  ·  当前层：%s' % (r, c, app.layer_name(app.layer)), bg=BG, fg=MUTED,
                 font=F(8)).pack(anchor='w', pady=(0, 4))

        # 当前功能（单行紧凑）
        cur_card = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        cur_card.pack(fill='x', pady=(0, 5))
        cur_in = tk.Frame(cur_card, bg=CARD)
        cur_in.pack(fill='x', padx=12, pady=5)
        code = app.cfg['layers'][app.layer][slot]
        tk.Label(cur_in, text='当前：%s — %s' % (kc_label(code), kc_desc(code)), bg=CARD, fg=TEXT,
                 font=F(9, True), anchor='w', justify='left', wraplength=400).pack(fill='x')

        # 按键捕获
        cap_card = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        cap_card.pack(fill='x', pady=(0, 5))
        tk.Label(cap_card, text='① 按下新的功能键（最快）', bg=CARD, fg=TEXT, font=F(9, True)).pack(
            anchor='w', padx=12, pady=(5, 3))
        self.cap_box = tk.Frame(cap_card, bg=CAP_BG, highlightbackground=CAP_BORDER, highlightthickness=2, cursor='hand2')
        self.cap_box.pack(fill='x', padx=12, pady=(0, 7))
        self.cap_lbl = tk.Label(self.cap_box, text='点这里，然后按下你想要的功能键', bg=CAP_BG, fg=CAP_FG,
                                font=F(9, True), cursor='hand2', pady=6)
        self.cap_lbl.pack(fill='x')
        for wdg in (self.cap_box, self.cap_lbl):
            wdg.bind('<Button-1>', lambda e: self.toggle_capture())

        # 快速层级入口
        lay_card = tk.Frame(body, bg=CARD, highlightbackground=PURPLE_BORDER, highlightthickness=1)
        lay_card.pack(fill='x', pady=(0, 5))
        tk.Label(lay_card, text='② 设为层级入口（进入指定层）', bg=CARD, fg=TEXT, font=F(9, True)).pack(
            anchor='w', padx=12, pady=(5, 3))
        lrow = tk.Frame(lay_card, bg=CARD)
        lrow.pack(fill='x', padx=12, pady=(0, 2))
        self.target_layer_var = tk.StringVar(value='%d %s' % (2, app.layer_name(2)))
        self.target_layer_box = self.ttk.Combobox(
            lrow, textvariable=self.target_layer_var, state='readonly', width=7, font=F(8), style='XD.TCombobox',
            values=['%d %s' % (i, app.layer_name(i)) for i in range(LAYERS)])
        self.target_layer_box.pack(side='left', padx=(0, 5))
        for text, base in [('MO 按住', 0x5220), ('TG 切换', 0x5260), ('TO 直达', 0x5200), ('OSL 单次', 0x5280)]:
            tk.Button(lrow, text=text, font=F(8, True), relief='flat', bg=LAYER_BTN_BG, fg=LAYER_BTN_FG,
                      activebackground=LAYER_BTN_HOVER, activeforeground=LAYER_BTN_ACTIVE_FG, padx=4, pady=3,
                      cursor='hand2', bd=0, command=lambda b=base: self.apply_layer(b)).pack(side='left', padx=(0, 3))
        tk.Label(lay_card, text='例：Menu → 第 3 层 → MO 按住（按住时进入）', bg=CARD, fg=MUTED,
                 font=F(8)).pack(anchor='w', padx=12, pady=(0, 5))

        # 底部按钮（先占住底部，窗口较矮时也始终可见）
        btns = tk.Frame(body, bg=BG)
        btns.pack(side='bottom', fill='x', pady=(6, 0))
        for text, cmd in [('透明 ▽', lambda: self.apply(0x0001)), ('空 ×', lambda: self.apply(0x0000))]:
            tk.Button(btns, text=text, font=F(9), relief='flat', bg=BTN_BG, fg=TEXT2, activebackground=BTN_HOVER,
                      padx=9, pady=4, cursor='hand2', bd=0, command=cmd).pack(side='left', padx=(0, 6))
        tk.Button(btns, text='确定', font=F(9, True), relief='flat', bg=ACCENT, fg='white', activebackground=ACCENT_HOVER,
                  activeforeground='white', padx=20, pady=4, cursor='hand2', bd=0, command=self.on_ok).pack(side='right')
        tk.Button(btns, text='取消', font=F(9), relief='flat', bg=BTN_BG, fg=TEXT2, activebackground=BTN_HOVER,
                  activeforeground=TEXT, padx=14, pady=4, cursor='hand2', bd=0, command=self.on_cancel).pack(
            side='right', padx=(0, 6))

        # 列表选择
        list_card = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        list_card.pack(fill='both', expand=True)
        tk.Label(list_card, text='③ 或从列表里选择', bg=CARD, fg=TEXT, font=F(9, True)).pack(
            anchor='w', padx=12, pady=(5, 3))
        filt = tk.Frame(list_card, bg=CARD)
        filt.pack(fill='x', padx=12, pady=(0, 4))
        self.cat_var = tk.StringVar(value='常用')
        self.cat_box = self.ttk.Combobox(filt, textvariable=self.cat_var, values=CATEGORIES, state='readonly', width=8,
                                         font=F(8), style='XD.TCombobox')
        self.cat_box.pack(side='left')
        self.cat_box.bind('<<ComboboxSelected>>', lambda e: self.refresh_list())
        tk.Label(filt, text='搜索', bg=CARD, fg=MUTED, font=F(8)).pack(side='left', padx=(6, 3))
        self.search_var = tk.StringVar()
        ent = tk.Entry(filt, textvariable=self.search_var, font=F(8), relief='flat', bd=0, bg=INPUT_BG, fg=TEXT,
                       insertbackground=ACCENT, highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        ent.pack(side='left', fill='x', expand=True, ipady=2)
        self.search_var.trace_add('write', lambda *a: self.refresh_list())

        lf = tk.Frame(list_card, bg=CARD)
        lf.pack(fill='both', expand=True, padx=12, pady=(0, 3))
        sb = self.ttk.Scrollbar(lf, orient='vertical', style='XD.Vertical.TScrollbar')
        sb.pack(side='right', fill='y')
        self.lb = tk.Listbox(lf, font=F(9), activestyle='none', relief='flat', highlightthickness=1,
                             bg=INPUT_BG, fg=TEXT, highlightbackground=BORDER, highlightcolor=ACCENT,
                             selectbackground=LIST_SELECT_BG, selectforeground=TEXT,
                             yscrollcommand=sb.set, height=6, exportselection=False)
        self.lb.pack(side='left', fill='both', expand=True)
        sb.config(command=self.lb.yview)
        self.lb.bind('<Double-Button-1>', lambda e: self.on_ok())
        self.lb.bind('<<ListboxSelect>>', lambda e: self._update_preview())
        self.preview = tk.Label(list_card, text='', bg=CARD, fg=MUTED, font=F(8), anchor='w')
        self.preview.pack(fill='x', padx=12, pady=(0, 4))

        self.items = []
        self.refresh_list()

    def refresh_list(self):
        cat = self.cat_var.get()
        q = self.search_var.get().strip().lower()
        items = []
        for code, label, c, desc in KEYCODES:
            if q:
                hay = ('%s %s %04x' % (label, desc, code)).lower()
                if q not in hay:
                    continue
            elif cat != '全部' and c != cat:
                continue
            items.append((code, label, c, desc))
        self.items = items
        self.lb.delete(0, 'end')
        for i, (code, label, c, desc) in enumerate(items):
            self.lb.insert('end', '  %-10s  %s' % (label, desc))
            try:
                self.lb.itemconfig(i, fg=key_colors(code)[1])
            except Exception:
                pass
        self.preview.config(text='', fg=MUTED)

    def apply_layer(self, base):
        try:
            n = int(self.target_layer_var.get().split()[0])
        except Exception:
            n = 1
        n = max(0, min(LAYERS - 1, n))
        self.apply(base | (n & 0x1F))

    def _update_preview(self):
        sel = self.lb.curselection()
        if not sel:
            return
        code, label, c, desc = self.items[sel[0]]
        self.preview.config(text='已选择：%s — %s' % (label, desc), fg=TEXT2)

    def on_ok(self):
        sel = self.lb.curselection()
        if not sel:
            self.preview.config(text='请先点上面的框按下键盘上的键，或在列表里选一个功能。', fg=DANGER)
            return
        self.apply(self.items[sel[0]][0])

    def on_cancel(self):
        self.stop_capture()
        self.app.close_editor()

    def apply(self, code):
        self.stop_capture()
        self.app.apply_key_edit(self.slot, code)

    # ---- 键盘捕获（低级键盘钩子；吞掉按下/松开，避免误输入或触发输入法）
    def toggle_capture(self):
        if self.capturing:
            self.stop_capture()
            self._cap_idle()
            return
        if self._install_hook():
            self.capturing = True
            self.cap_box.config(bg=CAP_ACTIVE_BG)
            self.cap_lbl.config(text='请按下你想要的功能键…（再点这里取消）', bg=CAP_ACTIVE_BG, fg=CAP_ACTIVE_FG)

    def _cap_idle(self):
        self.cap_box.config(bg=CAP_BG)
        self.cap_lbl.config(text='点这里，然后按下你想要的功能键', bg=CAP_BG, fg=CAP_FG)

    def _install_hook(self):
        try:
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            user32.SetWindowsHookExW.restype = ctypes.c_void_p
            user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD]
            user32.CallNextHookEx.restype = ctypes.c_ssize_t
            user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]
            user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
            self._user32 = user32
            HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)
            self.hook_proc = HOOKPROC(self._hook_cb)
            self.hook = user32.SetWindowsHookExW(13, ctypes.cast(self.hook_proc, ctypes.c_void_p), None, 0)
            if not self.hook:
                self.cap_lbl.config(text='无法启用按键捕获，请从下面列表选择', bg=DANGER_BG, fg=DANGER)
                return False
            return True
        except Exception as e:
            try:
                self.cap_lbl.config(text='无法启用按键捕获：%s' % e, bg=DANGER_BG, fg=DANGER)
            except Exception:
                pass
            return False

    def _hook_cb(self, ncode, wparam, lparam):
        if ncode == 0 and wparam in (0x0100, 0x0101, 0x0104, 0x0105):
            if wparam in (0x0100, 0x0104):
                try:
                    kb = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    vk = int(kb.vkCode)
                except Exception:
                    vk = -1
                try:
                    self.frame.after(0, self._captured, vk)
                except Exception:
                    pass
            return 1
        try:
            return self._user32.CallNextHookEx(None, ncode, wparam, lparam)
        except Exception:
            return 0

    def _captured(self, vk):
        if not self.capturing:
            return
        self.stop_capture()
        try:
            if not self.frame.winfo_exists():
                return
        except Exception:
            return
        code = VK_TO_QMK.get(vk)
        if code is None:
            self._cap_idle()
            self.cap_lbl.config(text='这个键无法识别（VK 0x%02X），请从下面列表选择' % (vk & 0xFF), bg=DANGER_BG, fg=DANGER)
            return
        self.apply(code)

    def stop_capture(self):
        self.capturing = False
        if self.hook:
            try:
                self._user32.UnhookWindowsHookEx(self.hook)
            except Exception:
                pass
            self.hook = None

    def destroy(self):
        self.stop_capture()
        if self._esc_id is not None:
            try:
                self.app.root.unbind('<Escape>', self._esc_id)
            except Exception:
                pass
            self._esc_id = None
        try:
            self.frame.destroy()
        except Exception:
            pass


# ---------------------------------------------------------------- 重命名层级对话框
class RenameDialog(object):
    """与主界面风格一致的改名弹窗：返回新名称字符串（留空则用默认名），取消返回 None"""

    def __init__(self, parent, layer_index, current_name, default_name):
        import tkinter as tk
        self.tk = tk
        self.result = None
        self.default_name = default_name
        w = tk.Toplevel(parent)
        self.win = w
        w.withdraw()
        w.title('重命名层级')
        w.configure(bg=CARD)
        w.resizable(False, False)
        w.transient(parent)
        try:
            if os.path.exists(ICON_PATH):
                w.iconbitmap(ICON_PATH)
        except Exception:
            pass

        head = tk.Frame(w, bg=CARD)
        head.pack(fill='x', padx=22, pady=(18, 0))
        tk.Label(head, text='重命名层级', bg=CARD, fg=TEXT, font=F(14, True)).pack(anchor='w')
        tk.Label(head, text='第 %d 层 · 当前名称「%s」' % (layer_index + 1, current_name), bg=CARD, fg=MUTED,
                 font=F(9)).pack(anchor='w', pady=(2, 0))

        body = tk.Frame(w, bg=CARD)
        body.pack(fill='x', padx=22, pady=(14, 0))
        top = tk.Frame(body, bg=CARD)
        top.pack(fill='x')
        tk.Label(top, text='新名称', bg=CARD, fg=MUTED, font=F(9)).pack(side='left')
        self.count_lbl = tk.Label(top, text='', bg=CARD, fg=MUTED, font=F(9))
        self.count_lbl.pack(side='right')

        self.var = tk.StringVar(value=current_name)
        self.var.trace_add('write', lambda *a: self._on_change())
        self.entry = tk.Entry(body, textvariable=self.var, font=F(11), relief='flat', bd=0,
                              bg=INPUT_BG, fg=TEXT, insertbackground=ACCENT,
                              highlightthickness=2, highlightbackground=BORDER, highlightcolor=ACCENT,
                              width=26)
        self.entry.pack(fill='x', ipady=7, pady=(6, 0))
        self.hint = tk.Label(body, text='最多 12 个字；留空则用默认名称「%s」' % default_name, bg=CARD, fg=MUTED,
                             font=F(9), anchor='w', justify='left')
        self.hint.pack(fill='x', pady=(6, 0))

        tk.Frame(w, bg=BORDER, height=1).pack(fill='x', pady=(16, 0))
        bar = tk.Frame(w, bg=CARD)
        bar.pack(fill='x', padx=22, pady=14)
        tk.Button(bar, text='取消', font=F(10), relief='flat', bg=BTN_BG, fg=TEXT2,
                  activebackground=BTN_HOVER, padx=20, pady=7, cursor='hand2', command=self.on_cancel).pack(side='right')
        tk.Button(bar, text='确定', font=F(10, True), relief='flat', bg=ACCENT, fg='white',
                  activebackground=ACCENT_HOVER, activeforeground='white', padx=26, pady=7, cursor='hand2',
                  command=self.on_ok).pack(side='right', padx=(0, 10))

        w.protocol('WM_DELETE_WINDOW', self.on_cancel)
        w.bind('<Escape>', lambda e: self.on_cancel())
        w.bind('<Return>', lambda e: self.on_ok())

        self._on_change()
        w.update_idletasks()
        W = max(480, w.winfo_reqwidth())
        H = w.winfo_reqheight()
        px = parent.winfo_rootx() + max(0, (parent.winfo_width() - W) // 2)
        py = parent.winfo_rooty() + max(0, (parent.winfo_height() - H) // 2)
        wa_l, wa_t, wa_r, wa_b = work_area(parent)
        px = max(wa_l, min(px, wa_r - W))
        py = max(wa_t, min(py, wa_b - H))
        w.geometry('%dx%d+%d+%d' % (W, H, px, py))
        w.deiconify()
        w.grab_set()
        w.after(60, self._focus)

    def _focus(self):
        try:
            self.win.focus_force()
            self.entry.focus_set()
            self.entry.selection_range(0, 'end')
            self.entry.icursor('end')
        except Exception:
            pass

    def _on_change(self):
        n = len(self.var.get().strip())
        self.count_lbl.config(text='%d / 12' % n, fg=DANGER if n > 12 else MUTED)

    def on_ok(self):
        s = self.var.get().strip().replace('\n', ' ').replace('\r', ' ')
        if len(s) > 12:
            self.hint.config(text='名字最多 12 个字，现在是 %d 个。' % len(s), fg=DANGER)
            return
        self.result = s if s else self.default_name
        self._destroy()

    def on_cancel(self):
        self.result = None
        self._destroy()

    def _destroy(self):
        try:
            self.win.grab_release()
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass


class LayerCheckDialog(object):
    """烧录前的层入口检查结果，返回 'fix'（自动修复并继续）/ 'continue'（忽略提示继续）/ 'cancel'"""

    def __init__(self, parent, trapped, unreachable, fixes_available):
        import tkinter as tk
        self.tk = tk
        self.result = 'cancel'
        w = tk.Toplevel(parent)
        self.win = w
        w.withdraw()
        w.title('烧录前检查：层级入口')
        w.configure(bg=CARD)
        w.resizable(False, False)
        w.transient(parent)
        try:
            if os.path.exists(ICON_PATH):
                w.iconbitmap(ICON_PATH)
        except Exception:
            pass

        head = tk.Frame(w, bg=CARD)
        head.pack(fill='x', padx=22, pady=(18, 0))
        if trapped:
            tk.Label(head, text='这里进去可能出不来', bg=CARD, fg=DANGER, font=F(14, True)).pack(anchor='w')
            tk.Label(head, text='烧录前检查到下面的层级入口会把你困在别的层里，建议先修复再烧录：',
                     bg=CARD, fg=MUTED, font=F(9)).pack(anchor='w', pady=(2, 0))
        else:
            tk.Label(head, text='有些层进不去', bg=CARD, fg=AMBER, font=F(14, True)).pack(anchor='w')
            tk.Label(head, text='下面这些层已经设了键位，但没有任何键能进入它们：',
                     bg=CARD, fg=MUTED, font=F(9)).pack(anchor='w', pady=(2, 0))

        body = tk.Frame(w, bg=CARD)
        body.pack(fill='x', padx=22, pady=(12, 0))
        if trapped:
            box = tk.Frame(body, bg=DANGER_BG, highlightbackground=DANGER_BORDER, highlightthickness=1)
            box.pack(fill='x', pady=(0, 10))
            for t in trapped:
                for i, r in enumerate(t['reasons']):
                    tk.Label(box, text=('• ' if i == 0 else '   ') + r, bg=DANGER_BG, fg=DANGER_FG, font=F(9),
                             anchor='w', justify='left', wraplength=580).pack(fill='x', padx=12,
                                                                              pady=(9 if i == 0 else 2, 9 if i == len(t['reasons']) - 1 else 2))
        if unreachable:
            box = tk.Frame(body, bg=WARN_BG, highlightbackground=WARN_BORDER, highlightthickness=1)
            box.pack(fill='x', pady=(0, 10))
            for u in unreachable:
                tk.Label(box, text='• ' + u['message'], bg=WARN_BG, fg=WARN_FG, font=F(9),
                         anchor='w', justify='left', wraplength=580).pack(fill='x', padx=12, pady=(9, 9))
            if trapped:
                tk.Label(body, text='（进不去的层不影响正常使用，可稍后在某个键上设 TG 或 MO 键进入）',
                         bg=CARD, fg=MUTED, font=F(9)).pack(anchor='w', pady=(0, 6))

        if trapped and not fixes_available:
            tk.Label(body, text='这种情况没法自动修复，请返回后在该层给一个空闲键设「TO(0) 直达基础层」。',
                     bg=CARD, fg=TEXT2, font=F(9), anchor='w', justify='left', wraplength=580).pack(fill='x', pady=(0, 6))

        tk.Frame(w, bg=BORDER, height=1).pack(fill='x', pady=(14, 0))
        bar = tk.Frame(w, bg=CARD)
        bar.pack(fill='x', padx=22, pady=14)
        if trapped:
            if fixes_available:
                tk.Button(bar, text='自动修复并烧录', font=F(10, True), relief='flat', bg=ACCENT, fg='white',
                          activebackground=ACCENT_HOVER, activeforeground='white', padx=20, pady=7, cursor='hand2',
                          command=lambda: self._close('fix')).pack(side='right')
                tk.Button(bar, text='返回修改', font=F(10), relief='flat', bg=BTN_BG, fg=TEXT2,
                          activebackground=BTN_HOVER, padx=20, pady=7, cursor='hand2',
                          command=lambda: self._close('cancel')).pack(side='right', padx=(0, 10))
            else:
                tk.Button(bar, text='返回修改', font=F(10, True), relief='flat', bg=ACCENT, fg='white',
                          activebackground=ACCENT_HOVER, activeforeground='white', padx=24, pady=7, cursor='hand2',
                          command=lambda: self._close('cancel')).pack(side='right')
        else:
            tk.Button(bar, text='仍然烧录', font=F(10, True), relief='flat', bg=ACCENT, fg='white',
                      activebackground=ACCENT_HOVER, activeforeground='white', padx=20, pady=7, cursor='hand2',
                      command=lambda: self._close('continue')).pack(side='right')
            tk.Button(bar, text='返回修改', font=F(10), relief='flat', bg=BTN_BG, fg=TEXT2,
                      activebackground=BTN_HOVER, padx=20, pady=7, cursor='hand2',
                      command=lambda: self._close('cancel')).pack(side='right', padx=(0, 10))

        w.protocol('WM_DELETE_WINDOW', lambda: self._close('cancel'))
        w.bind('<Escape>', lambda e: self._close('cancel'))

        w.update_idletasks()
        W = max(640, w.winfo_reqwidth())
        H = w.winfo_reqheight()
        wa_l, wa_t, wa_r, wa_b = work_area(parent)
        W = min(W, max(360, wa_r - wa_l - 20))
        H = min(H, max(240, wa_b - wa_t - 20))
        px = parent.winfo_rootx() + max(0, (parent.winfo_width() - W) // 2)
        py = parent.winfo_rooty() + max(0, (parent.winfo_height() - H) // 2)
        px = max(wa_l, min(px, wa_r - W))
        py = max(wa_t, min(py, wa_b - H))
        w.geometry('%dx%d+%d+%d' % (W, H, px, py))
        w.deiconify()
        w.grab_set()
        w.after(60, self._focus)

    def _focus(self):
        try:
            self.win.focus_force()
        except Exception:
            pass

    def _close(self, result):
        self.result = result
        try:
            self.win.grab_release()
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass


# ---------------------------------------------------------------- 主窗口
class App(object):
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk
        self.tk = tk
        self.ttk = ttk
        self.root = root
        self.q = queue.Queue()
        self.busy = False
        self.stop_flag = False
        self.selected_slot = None
        self.hover_slot = None
        self.key_rects = []
        self.device_state = 'none'
        self._dfu_dlg = None
        self._dfu_cancel = None
        self._dialog_open = False
        self.kb_layer = None
        self.last_kb_layer = None
        self.layer_sync = None
        self.theme = system_theme()
        apply_theme(self.theme)
        self._theme_job = None
        self.test_mode = False
        self.pressed_coords = set()
        self.last_pressed_info = None
        self._reading_cfg = False
        self.kb_live = None          # None=未知/未连接, True=新固件支持实时写入, False=旧固件
        self._live_busy = False      # 是否有一批实时写入正在进行
        self._live_target = None
        self._live_slots = None
        self._auto_adopt = False
        self._live_warned = False

        self.base_img = load_base()
        self.cfg = self._load_config()
        self.flash_snapshot = load_flash_snapshot()
        self.ui_state = self._load_ui_state()
        self.help_open = bool(self.ui_state.get('help_open', False))
        self.view = self.ui_state.get('view') if self.ui_state.get('view') in ('keys', 'lighting') else 'keys'
        self.editor = None
        self.test_counts = {}            # 按键测试：slot -> 已点击数
        self._test_hook = None
        self._test_hook_proc = None
        self._test_user32 = None
        self._old_imc = None
        self._ime_hwnd = None
        self.kb_light = None             # None=未知, True=固件支持灯光配置, False=固件较旧
        self.light_state = normalize_light(self.cfg.get('light'))
        self.light_dirty = False         # 本地灯光设置有改动尚未写入键盘
        self._light_busy = False
        self.layer = 0
        saved_layer = self.ui_state.get('layer')
        if isinstance(saved_layer, int) and not isinstance(saved_layer, bool) and 0 <= saved_layer < LAYERS:
            self.layer = saved_layer

        root.title('XD60 键盘配置器')
        setup_ttk(root)
        self._apply_window_geometry()
        root.configure(bg=BG)
        self._build_ui()
        self.apply_config_to_ui()
        self.refresh_sync_status()
        self.update_device(usb_status())
        self.start_monitor()
        self.layer_sync = LayerSync(self._hid_event_from_thread)
        self.layer_sync.start()
        self.root.after(80, self._pump)
        self._theme_job = self.root.after(1200, self._watch_theme)
        root.protocol('WM_DELETE_WINDOW', self.on_close)

    def _load_ui_state(self):
        data = load_json_file(UI_STATE_PATH)
        return data if isinstance(data, dict) else {}

    def _apply_window_geometry(self):
        """按屏幕可用区域自适应窗口大小，并恢复上次的位置（超出屏幕则拉回可见范围）"""
        root = self.root
        wa_l, wa_t, wa_r, wa_b = work_area(root)
        W, H = wa_r - wa_l, wa_b - wa_t
        avail_h = max(420, H - 28)          # 给标题栏留空间
        min_w = min(1120, W)
        min_h = min(740, avail_h)
        def_w, def_h = min(1280, W), min(900, avail_h)

        m = GEOM_RE.match(self.ui_state.get('geometry') or '')
        if m:
            w = max(min_w, min(int(m.group(1)), W))
            h = max(min_h, min(int(m.group(2)), avail_h))
            x = max(wa_l, min(int(m.group(3)), wa_r - w))
            y = max(wa_t, min(int(m.group(4)), wa_b - h))
        else:
            w, h = def_w, def_h
            x = wa_l + (W - w) // 2
            y = wa_t + (H - h) // 2
        root.minsize(min_w, min_h)
        root.geometry('%dx%d+%d+%d' % (w, h, x, y))
        if self.ui_state.get('zoomed'):
            try:
                root.state('zoomed')
            except Exception:
                pass

    def _save_ui_state(self):
        st = {}
        try:
            zoomed = (self.root.state() == 'zoomed')
        except Exception:
            zoomed = False
        if zoomed:
            st['zoomed'] = True
            if isinstance(self.ui_state.get('geometry'), str):
                st['geometry'] = self.ui_state['geometry']
        else:
            try:
                st['geometry'] = self.root.geometry()
            except Exception:
                pass
        st['layer'] = int(self.layer)
        st['help_open'] = bool(getattr(self, 'help_open', False))
        st['view'] = getattr(self, 'view', 'keys')
        self.ui_state = st
        save_json_file(UI_STATE_PATH, st)

    # ---- 跟随系统深浅色
    def _watch_theme(self):
        self._theme_job = None
        if self.stop_flag:
            return
        try:
            want = system_theme()
            if want != self.theme and not self.busy and not self._dialog_open and not self.test_mode:
                self.set_theme(want)
        except Exception:
            pass
        try:
            self._theme_job = self.root.after(1500, self._watch_theme)
        except Exception:
            pass

    def set_theme(self, name):
        if name == self.theme:
            return
        self.theme = name
        apply_theme(name)
        self._rebuild_ui()

    def _rebuild_ui(self):
        """切换深浅色后按新配色重建界面，保留配置、当前层和选中的键"""
        root = self.root
        setup_ttk(root)
        for w in list(root.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        root.configure(bg=BG)
        self._build_ui()
        self.layout_var.set(dict(LAYOUT_NAMES).get(self.cfg['layout'], LAYOUT_NAMES[0][1]))
        self.refresh_tabs()
        self.redraw()
        self.refresh_info()
        self.refresh_sync_status()
        self.update_device(self.device_state)
        self._refresh_light_ui()

    # ---- 配置读写
    def _load_config(self):
        try:
            if os.path.exists(CONFIG_PATH):
                with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                    cfg = normalize_config(json.load(f))
                if cfg:
                    return cfg
        except Exception:
            pass
        cfg = default_config()
        try:
            self._write_config(cfg)
        except Exception:
            pass
        return cfg

    @staticmethod
    def _write_config(cfg):
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)

    def save_config(self, push_live=True):
        try:
            self._write_config(self.cfg)
        except Exception as e:
            try:
                self.flash_note.config(text='保存配置失败：%s' % e)
            except Exception:
                pass
        self.refresh_sync_status()
        # 类 VIA：改完立即通过 raw HID 写入键盘（如果键盘支持且已连接）
        if push_live:
            self.request_live_sync()

    def refresh_sync_status(self):
        """刷新键盘同步状态：已实时同步 / 有改动未写入 / 固件较旧 等"""
        lbl = getattr(self, 'sync_lbl', None)
        if lbl is None:
            return
        try:
            live = bool(getattr(self, 'kb_live', False))
            n = sync_diff_count(self.cfg, self.flash_snapshot, count_layout=not live)
            if getattr(self, '_live_busy', False):
                lbl.config(text='正在写入键盘…', fg=ACCENT)
            elif self.kb_live is False and self.device_state == 'kbd':
                lbl.config(text='● 键盘固件较旧：烧录一次固件后即可实时改键', fg=AMBER)
            elif n is None:
                lbl.config(text='尚未读取键盘状态 · 连接后自动同步', fg=MUTED)
            elif n == 0:
                ts = self.flash_snapshot.get('time') or 0
                if live:
                    if ts:
                        lbl.config(text='✓ 已实时同步到键盘（%s）' % time.strftime('%H:%M', time.localtime(ts)), fg=GREEN)
                    else:
                        lbl.config(text='✓ 已与键盘同步', fg=GREEN)
                elif ts:
                    lbl.config(text='✓ 键盘已是最新（%s 烧录）' % time.strftime('%m-%d %H:%M', time.localtime(ts)), fg=GREEN)
                else:
                    lbl.config(text='✓ 键盘已是最新固件', fg=GREEN)
            elif self.device_state == 'kbd':
                lbl.config(text='● 有 %d 处改动还没写入键盘' % n, fg=AMBER)
            else:
                lbl.config(text='● 有 %d 处改动还没写入键盘（连接后自动写入）' % n, fg=AMBER)
        except Exception:
            pass

    # ---- 类 VIA 实时写入（EEPROM 动态键位表）
    def request_live_sync(self):
        if self.busy or self._reading_cfg or self._live_busy:
            return
        if not getattr(self, 'kb_live', False):
            return
        if self.layer_sync is None:
            return
        entries, present = live_diff_entries(self.cfg, self.flash_snapshot)
        if not entries:
            self.refresh_sync_status()
            return
        self._live_busy = True
        self._live_target = {'layout': self.cfg['layout'], 'layers': [list(r) for r in self.cfg['layers']]}
        self._live_slots = set(present)
        self.flash_note.config(text='正在写入键盘（%d 处改动）…' % len(entries))
        self.refresh_sync_status()
        self.layer_sync.request_live_write(entries)

    def _on_live_result(self, value):
        try:
            meta, ok, count = value
        except Exception:
            meta, ok, count = None, False, 0
        self._live_busy = False
        target = self._live_target
        slots = self._live_slots or set()
        self._live_target = None
        self._live_slots = None
        if self.busy:
            # 正在烧录固件，忽略这次结果
            return
        if ok and target is not None:
            prev = self.flash_snapshot
            layers = []
            for L in range(LAYERS):
                row = list(prev['layers'][L]) if prev else [0x0000] * 67
                for s in slots:
                    row[s] = target['layers'][L][s]
                layers.append(row)
            rec = {'time': time.time(), 'layout': target['layout'], 'layers': layers}
            if save_json_file(FLASH_SNAPSHOT_PATH, rec):
                self.flash_snapshot = rec
            self._live_warned = False
            self.flash_note.config(text='已写入键盘（%d 处改动）' % count)
            self.refresh_sync_status()
            if sync_diff_count(self.cfg, self.flash_snapshot, count_layout=False) > 0:
                self.request_live_sync()
        else:
            self.flash_note.config(text='写入键盘失败：请检查连接后重试，或烧录一次固件')
            self.refresh_sync_status()
            if not self._live_warned:
                self._live_warned = True
                self.tk.messagebox.showwarning(
                    '写入键盘失败',
                    '这次改键没能实时写入键盘。\n\n可能原因：\n· 键盘里的固件较旧或不是本配置器的最新固件\n· USB 连接中断\n\n改动已保存在本地；连接恢复或烧录最新固件后会自动写入。',
                    parent=self.root)

    # ---- 界面搭建
    def _build_ui(self):
        tk, ttk = self.tk, self.ttk
        root = self.root

        header = tk.Frame(root, bg=CARD)
        header.pack(fill='x')
        left = tk.Frame(header, bg=CARD)
        left.pack(side='left', padx=20, pady=12)
        tk.Label(left, text='XD60 键盘配置器', bg=CARD, fg=TEXT, font=F(15, True)).pack(anchor='w')
        tk.Label(left, text='点一下键位  →  按下想要的新功能键  →  自动写入键盘（无需烧录）', bg=CARD, fg=MUTED, font=F(9)).pack(anchor='w', pady=(2, 0))

        # 顶部导航：按键配置 / 灯光效果（同窗口内切换独立页面，不是弹窗）
        nav = tk.Frame(header, bg=CARD)
        nav.pack(side='left', padx=(26, 0))
        self.nav_keys_btn = tk.Button(nav, text='按键配置', font=F(10, True), relief='flat', bd=0, padx=15, pady=7,
                                      cursor='hand2', command=lambda: self.switch_view('keys'))
        self.nav_keys_btn.pack(side='left', padx=(0, 4))
        self.nav_light_btn = tk.Button(nav, text='灯光效果', font=F(10, True), relief='flat', bd=0, padx=15, pady=7,
                                       cursor='hand2', command=lambda: self.switch_view('lighting'))
        self.nav_light_btn.pack(side='left')

        # 配置工具收进「更多」菜单，降低误点「恢复默认」的风险
        self.more_btn = tk.Menubutton(header, text='更多 ▾', font=F(9, True), bg=CARD, fg=TEXT2, activebackground=BTN_BG,
                                      activeforeground=TEXT, relief='flat', bd=0, highlightthickness=0,
                                      padx=10, pady=6, cursor='hand2')
        self.more_menu = tk.Menu(self.more_btn, tearoff=0, bg=CARD, fg=TEXT, activebackground=ACCENT,
                                 activeforeground='white', font=F(10), bd=1, relief='flat', activeborderwidth=0)
        self.more_menu.add_command(label='导出配置…', command=self.on_export)
        self.more_menu.add_command(label='导入配置…', command=self.on_import)
        self.more_menu.add_command(label='从键盘读回配置…', command=self.on_read_keyboard)
        self.more_menu.add_separator()
        self.more_menu.add_command(label='恢复默认键位…', command=self.on_reset)
        self.more_btn.config(menu=self.more_menu)
        self.more_btn.pack(side='right', padx=(0, 14))
        self.test_btn = tk.Button(header, text='按键测试', font=F(9, True), bg=CARD, fg=TEXT2,
                                  activebackground=BTN_BG, activeforeground=TEXT, relief='flat', bd=0,
                                  highlightthickness=0, padx=10, pady=6, cursor='hand2', command=self.on_toggle_test)
        self.test_btn.pack(side='right', padx=(0, 4))
        self.dev_lbl = tk.Label(header, text='● 正在检测键盘…', bg=CARD, fg=MUTED, font=F(10))
        self.dev_lbl.pack(side='right', padx=(10, 8))
        self._style_test_btn()
        tk.Frame(root, bg=BORDER, height=1).pack(fill='x')

        self.content = tk.Frame(root, bg=BG)
        self.content.pack(fill='both', expand=True)
        self.page_keys = tk.Frame(self.content, bg=BG)
        self.page_light = tk.Frame(self.content, bg=BG)

        self._build_keys_page(self.page_keys)
        self._build_light_page(self.page_light)
        self._apply_view()
        try:
            self.root.bind_all('<MouseWheel>', self._on_mousewheel)
        except Exception:
            pass

    # ---- 「按键配置」页
    def _build_keys_page(self, parent):
        tk, ttk = self.tk, self.ttk
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill='x', padx=16, pady=(12, 6))
        tk.Label(bar, text='配列', bg=BG, fg=TEXT, font=F(10, True)).pack(side='left')
        self.layout_var = tk.StringVar()
        self.layout_box = ttk.Combobox(bar, textvariable=self.layout_var, values=[n for _, n in LAYOUT_NAMES],
                                       state='readonly', width=21, font=F(10), style='XD.TCombobox')
        self.layout_box.pack(side='left', padx=(8, 14))
        self.layout_box.bind('<<ComboboxSelected>>', self.on_layout_selected)
        tk.Label(bar, text='层级', bg=BG, fg=TEXT, font=F(10, True)).pack(side='left')
        self.tabs_frame = tk.Frame(bar, bg=BG)
        self.tabs_frame.pack(side='left', padx=(8, 0))
        self.tab_btns = []
        for i in range(LAYERS):
            b = tk.Button(self.tabs_frame, text=self.tab_text(i), font=F(9, True), relief='flat', bd=0,
                          padx=6, pady=7, cursor='hand2', command=lambda i=i: self.set_layer(i))
            b.pack(side='left', padx=2)
            b.bind('<Double-Button-1>', lambda e, i=i: self.rename_layer(i))
            self.tab_btns.append(b)

        main = tk.Frame(parent, bg=BG)
        main.pack(fill='both', expand=True, padx=16, pady=(0, 12))

        self.right_col = tk.Frame(main, bg=BG, width=330)
        self.right_col.pack(side='right', fill='y', padx=(14, 0))
        self.right_col.pack_propagate(False)

        self.right_bottom = tk.Frame(self.right_col, bg=BG)
        self.right_bottom.pack(side='bottom', fill='x')
        self.flash_btn = tk.Button(self.right_bottom, text='烧录固件到键盘', bg=ACCENT, fg='white', activebackground=ACCENT_HOVER,
                                   activeforeground='white', font=F(13, True), relief='flat', bd=0, pady=7,
                                   cursor='hand2', command=self.on_flash, disabledforeground=DISABLED_FG)
        self.flash_btn.pack(fill='x')
        self.sync_lbl = tk.Label(self.right_bottom, text='', bg=BG, fg=MUTED, font=F(9, True))
        self.sync_lbl.pack(pady=(4, 0))
        self.flash_note = tk.Label(self.right_bottom, text='改键实时写入键盘 · 仅更新/修复固件时才需烧录', bg=BG, fg=MUTED, font=F(9))
        self.flash_note.pack(pady=(2, 3))

        # 上层卡片区可纵向滚动（窗口矮或展开「怎么用」时自动出现滚动条），烧录按钮始终固定在最下面
        self.right_area = tk.Frame(self.right_col, bg=BG)
        self.right_area.pack(side='top', fill='both', expand=True)
        self.right_area.grid_rowconfigure(0, weight=1)
        self.right_area.grid_columnconfigure(0, weight=1)
        self.right_canvas = tk.Canvas(self.right_area, bg=BG, highlightthickness=0, bd=0, width=300)
        self.right_canvas.grid(row=0, column=0, sticky='nsew')
        self.right_inner = tk.Frame(self.right_canvas, bg=BG)
        self._right_win = self.right_canvas.create_window((0, 0), window=self.right_inner, anchor='nw')
        self.right_sb = ttk.Scrollbar(self.right_area, orient='vertical', style='XD.Vertical.TScrollbar',
                                      command=self.right_canvas.yview)
        self._sb_shown = False
        self.right_inner.bind('<Configure>', lambda e: self.root.after_idle(self._update_scrollbar))
        self.right_canvas.bind('<Configure>', self._on_right_canvas_configure)

        self._build_help_card(self.right_inner)
        self._build_test_card(self.right_inner)

        c = self._card(self.right_inner, '当前选中的键')
        self.sel_title = tk.Label(c, text='还没有选择键位', bg=CARD, fg=TEXT, font=F(11, True), anchor='w',
                                  justify='left', wraplength=285)
        self.sel_title.pack(fill='x')
        self.sel_desc = tk.Label(c, text='点击左边键盘上的任意一个键，就可以修改它的功能。', bg=CARD, fg=MUTED,
                                 font=F(9), anchor='w', justify='left', wraplength=285)
        self._sel_desc_shown = False

        c = self._card(self.right_inner, '层级')
        self.layer_desc = tk.Label(c, text='', bg=CARD, fg=TEXT2, font=F(9), anchor='w', justify='left', wraplength=285)
        self.layer_desc.pack(fill='x')
        row = tk.Frame(c, bg=CARD)
        row.pack(fill='x', pady=(6, 0))
        self.btn_copy = tk.Button(row, text='复制上一层', font=F(9), relief='flat', bg=BTN_BG, fg=TEXT2,
                                  activebackground=BTN_HOVER, padx=8, pady=4, cursor='hand2', command=self.on_copy_prev)
        self.btn_copy.pack(side='left')
        self.btn_clear = tk.Button(row, text='清空', font=F(9), relief='flat', bg=BTN_BG, fg=TEXT2,
                                   activebackground=BTN_HOVER, padx=8, pady=3, cursor='hand2', command=self.on_clear_layer)
        self.btn_clear.pack(side='left', padx=(6, 0))
        self.btn_rename = tk.Button(row, text='改名', font=F(9), relief='flat', bg=BTN_BG, fg=TEXT2,
                                    activebackground=BTN_HOVER, padx=8, pady=3, cursor='hand2', command=self.on_rename_layer)
        self.btn_rename.pack(side='left', padx=(6, 0))

        left_card = tk.Frame(main, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left_card.pack(side='left', fill='both', expand=True)
        self.canvas = tk.Canvas(left_card, bg=CARD, highlightthickness=0, bd=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self.redraw())
        self.canvas.bind('<Motion>', self.on_motion)
        self.canvas.bind('<Leave>', self.on_leave)
        self.canvas.bind('<Button-1>', self.on_click)
        self._apply_help_state()

    # ---- 「灯光效果」独立页（同窗口内页面，不是弹窗）
    def _light_card(self, parent, title, subtitle=''):
        tk = self.tk
        outer = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        tk.Label(outer, text=title, bg=CARD, fg=TEXT, font=F(10, True)).pack(anchor='w', padx=14, pady=(7, 0))
        if subtitle:
            tk.Label(outer, text=subtitle, bg=CARD, fg=MUTED, font=F(8)).pack(anchor='w', padx=14, pady=(0, 0))
        inner = tk.Frame(outer, bg=CARD)
        inner.pack(fill='x', padx=14, pady=(5, 8))
        return outer, inner

    def _make_tile(self, parent, title, desc, command):
        tk = self.tk
        f = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, cursor='hand2')
        t = tk.Label(f, text=title, bg=CARD, fg=TEXT, font=F(9, True), cursor='hand2')
        t.pack(pady=(6, 0))
        d = tk.Label(f, text=desc, bg=CARD, fg=MUTED, font=F(8), cursor='hand2', justify='center', wraplength=210)
        d.pack(pady=(0, 6))
        for w in (f, t, d):
            w.bind('<Button-1>', lambda e, c=command: c())
        return {'frame': f, 'title': t, 'desc': d}

    def _style_tile(self, tile, active):
        if active:
            tile['frame'].config(bg=TILE_ACTIVE_BG, highlightbackground=TILE_ACTIVE_BORDER, highlightthickness=2)
            tile['title'].config(bg=TILE_ACTIVE_BG, fg=TILE_ACTIVE_TITLE)
            tile['desc'].config(bg=TILE_ACTIVE_BG, fg=TILE_ACTIVE_DESC)
        else:
            tile['frame'].config(bg=CARD, highlightbackground=BORDER, highlightthickness=1)
            tile['title'].config(bg=CARD, fg=TEXT)
            tile['desc'].config(bg=CARD, fg=MUTED)

    def _build_light_page(self, parent):
        tk, ttk = self.tk, self.ttk
        wrap = tk.Frame(parent, bg=BG)
        wrap.pack(fill='both', expand=True, padx=16, pady=(12, 12))
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)
        self.light_canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0, bd=0)
        self.light_canvas.grid(row=0, column=0, sticky='nsew')
        self.light_sb = ttk.Scrollbar(wrap, orient='vertical', style='XD.Vertical.TScrollbar', command=self.light_canvas.yview)
        self._light_sb_shown = False
        inner = tk.Frame(self.light_canvas, bg=BG)
        self.light_inner = inner
        self._light_win = self.light_canvas.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', self._on_light_inner_configure)
        self.light_canvas.bind('<Configure>', self._on_light_canvas_configure)

        top = tk.Frame(inner, bg=BG)
        top.pack(fill='x', pady=(0, 7))
        tl = tk.Frame(top, bg=BG)
        tl.pack(side='left')
        tk.Label(tl, text='灯光效果', bg=BG, fg=TEXT, font=F(14, True)).pack(anchor='w')
        tk.Label(tl, text='点一下设置就会立即写入键盘并记住 · 不需要烧录', bg=BG, fg=MUTED, font=F(9)).pack(anchor='w', pady=(1, 0))
        self.light_status = tk.Label(top, text='', bg=BG, fg=MUTED, font=F(9, True))
        self.light_status.pack(side='right', anchor='s', pady=(0, 2))

        row = tk.Frame(inner, bg=BG)
        row.pack(fill='x', pady=(0, 7))
        row.grid_columnconfigure(0, weight=3, uniform='r1')
        row.grid_columnconfigure(1, weight=2, uniform='r1')
        outer0, in0 = self._light_card(row, '电源与亮度', '关闭后背光完全熄灭，设置会被记住')
        outer0.grid(row=0, column=0, sticky='nsew', padx=(0, 6))
        r0 = tk.Frame(in0, bg=CARD)
        r0.pack(fill='x')
        self.light_power_btn = tk.Button(r0, text='已开启', font=F(10, True), relief='flat', bd=0, padx=14, pady=3,
                                         cursor='hand2', command=self.on_toggle_light_power)
        self.light_power_btn.pack(side='left')
        tk.Label(r0, text='亮度', bg=CARD, fg=MUTED, font=F(9)).pack(side='left', padx=(14, 4))
        self.light_level_btns = []
        for lv in range(1, 7):
            b = tk.Button(r0, text=str(lv), width=2, font=F(9, True), relief='flat', bd=0, pady=1, cursor='hand2',
                          command=lambda lv=lv: self.on_set_light_level(lv))
            b.pack(side='left', padx=2)
            self.light_level_btns.append(b)
        tk.Label(in0, text='1 = 最暗 · 6 = 最亮', bg=CARD, fg=MUTED, font=F(8)).pack(anchor='w', pady=(3, 0))

        outer1, in1 = self._light_card(row, '动画速度', '控制呼吸 / 心跳 / 涟漪的节奏快慢')
        outer1.grid(row=0, column=1, sticky='nsew', padx=(6, 0))
        r1 = tk.Frame(in1, bg=CARD)
        r1.pack(fill='x')
        self.light_tempo_btns = {}
        for label, sp in LIGHT_TEMPOS:
            b = tk.Button(r1, text=label, font=F(9, True), relief='flat', bd=0, padx=14, pady=3, cursor='hand2',
                          command=lambda sp=sp: self.on_set_light_tempo(sp))
            b.pack(side='left', padx=(0, 6))
            self.light_tempo_btns[sp] = b
        tk.Label(in1, text='常亮模式不受速度影响', bg=CARD, fg=MUTED, font=F(8)).pack(anchor='w', pady=(3, 0))

        og, oi = self._light_card(inner, '自动灯效组', '没有按键操作时循环播放的灯效 · 点下面任意一个模式即切换到这一组')
        og.pack(fill='x', pady=(0, 7))
        grid = tk.Frame(oi, bg=CARD)
        grid.pack(fill='x')
        self.light_mode_tiles = []
        for i, (nm, desc) in enumerate(LIGHT_MODES):
            grid.grid_columnconfigure(i, weight=1, uniform='m')
            t = self._make_tile(grid, nm, desc, lambda i=i: self.on_select_light_mode(i))
            t['frame'].grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else 8, 0))
            self.light_mode_tiles.append(t)

        rg, ri = self._light_card(inner, '按键联动组', '灯光跟随按键动作变化 · 点下面任意一种效果即切换到这一组')
        rg.pack(fill='x', pady=(0, 7))
        grid2 = tk.Frame(ri, bg=CARD)
        grid2.pack(fill='x')
        self.light_reaction_tiles = []
        for i, (nm, desc) in enumerate(LIGHT_REACTIONS):
            r, c = divmod(i, 3)
            grid2.grid_columnconfigure(c, weight=1, uniform='k')
            t = self._make_tile(grid2, nm, desc, lambda i=i: self.on_select_light_reaction(i))
            t['frame'].grid(row=r, column=c, sticky='nsew', padx=(0 if c == 0 else 6, 0), pady=(0 if r == 0 else 6, 0))
            self.light_reaction_tiles.append(t)

        warn = tk.Frame(inner, bg=WARN_BG, highlightbackground=WARN_BORDER, highlightthickness=1)
        self.light_warn = warn
        wi = tk.Frame(warn, bg=WARN_BG)
        wi.pack(fill='x', padx=14, pady=10)
        tk.Label(wi, text='键盘里的固件还不支持灯光配置：点一次「烧录固件到键盘」更新固件后即可使用这个页面（键位不会丢）。',
                 bg=WARN_BG, fg=WARN_FG, font=F(9), justify='left', anchor='w').pack(side='left')
        tk.Button(wi, text='烧录固件到键盘', font=F(9, True), relief='flat', bg=AMBER, fg='white', activebackground=WARN_BORDER,
                  activeforeground='white', padx=12, pady=5, cursor='hand2', bd=0, command=self.on_flash).pack(side='right')

        tk.Label(inner, text='提示：Fn 层上的灯光键仍可临时切换灯效 / 亮度；这里点选的设置会通过 raw HID 立即写入键盘并保存在 EEPROM，重启后依然有效。',
                 bg=BG, fg=MUTED, font=F(8), justify='left', anchor='w').pack(fill='x', pady=(0, 6))
        self._refresh_light_ui()

    def _apply_view(self):
        if not hasattr(self, 'page_keys'):
            return
        for p in (self.page_keys, self.page_light):
            try:
                p.pack_forget()
            except Exception:
                pass
        page = self.page_light if getattr(self, 'view', 'keys') == 'lighting' else self.page_keys
        page.pack(fill='both', expand=True)
        for name, btn in (('keys', getattr(self, 'nav_keys_btn', None)), ('lighting', getattr(self, 'nav_light_btn', None))):
            if btn is None:
                continue
            if name == self.view:
                btn.config(bg=ACCENT, fg='white', activebackground=ACCENT, activeforeground='white')
            else:
                btn.config(bg=CARD, fg=TEXT2, activebackground=BTN_BG, activeforeground=TEXT)
        try:
            self.root.after_idle(self._update_light_scrollbar)
        except Exception:
            pass

    def switch_view(self, name):
        name = 'lighting' if name == 'lighting' else 'keys'
        if self.busy:
            return
        if name == self.view:
            self._apply_view()
            return
        if self.test_mode:
            self._exit_test(show_note=False)
        if self.editor is not None:
            self.close_editor()
        self.view = name
        self._apply_view()
        try:
            self.ui_state['view'] = name
            save_json_file(UI_STATE_PATH, self.ui_state)
        except Exception:
            pass
        if name == 'lighting':
            if getattr(self, 'kb_light', None) is True and self.layer_sync is not None and not self._light_busy:
                if self.light_dirty:
                    self.layer_sync.request_light_set(dict(self.light_state))
                else:
                    self.layer_sync.request_light_get()
            self._refresh_light_ui()
        else:
            try:
                self.root.after_idle(self.redraw)
            except Exception:
                pass

    # ---- 灯光页面滚动
    def _on_light_inner_configure(self, _e=None):
        try:
            self.root.after_idle(self._update_light_scrollbar)
        except Exception:
            pass

    def _on_light_canvas_configure(self, e):
        try:
            self.light_canvas.itemconfigure(self._light_win, width=e.width)
            self.root.after_idle(self._update_light_scrollbar)
        except Exception:
            pass

    def _update_light_scrollbar(self):
        try:
            if not hasattr(self, 'light_canvas') or not self.light_canvas.winfo_exists():
                return
            if getattr(self, 'view', 'keys') != 'lighting':
                return
            w = max(1, self.light_canvas.winfo_width())
            h = max(1, self.light_canvas.winfo_height())
            ih = self.light_inner.winfo_reqheight()
            self.light_canvas.configure(scrollregion=(0, 0, w, max(h, ih)))
            need = ih > h + 1
            if need != getattr(self, '_light_sb_shown', False):
                self._light_sb_shown = need
                if need:
                    self.light_sb.grid(row=0, column=1, sticky='ns')
                else:
                    self.light_sb.grid_remove()
                    self.light_canvas.yview_moveto(0)
        except Exception:
            pass

    # ---- 灯光设置交互
    def _change_light(self, **kw):
        if self.busy:
            return
        st = dict(self.light_state)
        st.update(kw)
        st = normalize_light(st)
        if st == self.light_state and not self.light_dirty:
            return
        self.light_state = st
        self.cfg['light'] = dict(st)
        self.save_config(push_live=False)
        self.light_dirty = True
        self._apply_light_state()

    def on_toggle_light_power(self):
        self._change_light(enabled=not self.light_state['enabled'])

    def on_set_light_level(self, lv):
        self._change_light(level=lv, enabled=True)

    def on_set_light_tempo(self, sp):
        self._change_light(tempo=sp)

    def on_select_light_mode(self, m):
        self._change_light(group=0, mode=m)

    def on_select_light_reaction(self, r):
        self._change_light(group=1, reaction=r)

    def _apply_light_state(self):
        self._light_busy = False
        if self.layer_sync is not None and getattr(self, 'kb_light', None) is True and not self.busy:
            self._light_busy = True
            self.flash_note.config(text='正在写入灯光设置…')
            self.layer_sync.request_light_set(dict(self.light_state))
        else:
            if getattr(self, 'kb_light', None) is False and self.device_state == 'kbd':
                self.flash_note.config(text='灯光设置已保存（键盘固件较旧，更新后生效）')
            else:
                self.flash_note.config(text='灯光设置已保存（连接键盘后自动写入）')
        self._refresh_light_ui()

    def _on_light_state(self, value):
        if not isinstance(value, dict) or getattr(self, '_light_busy', False):
            return
        self.light_state = normalize_light(value)
        self.cfg['light'] = dict(self.light_state)
        self.light_dirty = False
        self.save_config(push_live=False)
        self._refresh_light_ui()

    def _on_light_result(self, value):
        try:
            state, ok = value
        except Exception:
            state, ok = None, False
        self._light_busy = False
        if ok and isinstance(state, dict):
            self.light_dirty = False
            self.light_state = normalize_light(state)
            self.cfg['light'] = dict(self.light_state)
            self.save_config(push_live=False)
            self.flash_note.config(text='灯光设置已写入键盘')
        else:
            self.light_dirty = True
            self.flash_note.config(text='写入灯光设置失败：请检查连接或更新固件')
        self._refresh_light_ui()

    def _refresh_light_ui(self):
        if not hasattr(self, 'light_power_btn'):
            return
        try:
            st = normalize_light(self.light_state)
            enabled = st['enabled']
            if getattr(self, '_light_busy', False):
                self.light_status.config(text='正在写入灯光设置…', fg=ACCENT)
            elif getattr(self, 'kb_light', None) is True:
                if self.light_dirty:
                    self.light_status.config(text='● 有改动尚未写入键盘', fg=AMBER)
                else:
                    self.light_status.config(text='✓ 已实时同步到键盘', fg=GREEN)
            elif getattr(self, 'kb_light', None) is False:
                self.light_status.config(text='● 键盘固件较旧：更新固件后可配置灯光', fg=AMBER)
            else:
                self.light_status.config(text='● 未连接键盘：设置会保存在本地', fg=MUTED)
            if enabled:
                self.light_power_btn.config(text='已开启', bg=ACCENT, fg='white', activebackground=ACCENT_HOVER, activeforeground='white')
            else:
                self.light_power_btn.config(text='已关闭', bg=BTN_BG, fg=TEXT2, activebackground=BTN_HOVER, activeforeground=TEXT)
            for i, b in enumerate(self.light_level_btns):
                lv = i + 1
                if st['level'] == lv:
                    b.config(bg=ACCENT if enabled else BTN_HOVER, fg='white' if enabled else TEXT,
                             activebackground=ACCENT if enabled else BTN_HOVER, activeforeground='white' if enabled else TEXT)
                else:
                    b.config(bg=BTN_BG, fg=TEXT2, activebackground=BTN_HOVER, activeforeground=TEXT)
            for sp, b in self.light_tempo_btns.items():
                if st['tempo'] == sp:
                    b.config(bg=ACCENT, fg='white', activebackground=ACCENT, activeforeground='white')
                else:
                    b.config(bg=BTN_BG, fg=TEXT2, activebackground=BTN_HOVER, activeforeground=TEXT)
            for i, t in enumerate(self.light_mode_tiles):
                self._style_tile(t, st['group'] == 0 and st['mode'] == i)
            for i, t in enumerate(self.light_reaction_tiles):
                self._style_tile(t, st['group'] == 1 and st['reaction'] == i)
            if getattr(self, 'kb_light', None) is False and self.device_state == 'kbd':
                if not self.light_warn.winfo_ismapped():
                    self.light_warn.pack(fill='x', pady=(0, 10))
            else:
                try:
                    self.light_warn.pack_forget()
                except Exception:
                    pass
        except Exception:
            pass

    # ---- 右侧「怎么用」折叠卡片与滚动
    def _build_help_card(self, parent):
        tk = self.tk
        outer = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        outer.pack(fill='x', pady=(0, 4))
        self.help_outer = outer
        head = tk.Frame(outer, bg=CARD, cursor='hand2')
        head.pack(fill='x')
        self.help_title = tk.Label(head, text='怎么用', bg=CARD, fg=MUTED, font=F(9, True), cursor='hand2')
        self.help_title.pack(side='left', padx=(14, 0), pady=(4, 3))
        self.help_arrow = tk.Label(head, text='', bg=CARD, fg=ACCENT, font=F(9, True), cursor='hand2')
        self.help_arrow.pack(side='right', padx=(0, 12), pady=(4, 3))
        self.help_body = tk.Frame(outer, bg=CARD)
        lines = [
            '① 点一个键，右侧栏直接编辑（不弹窗）',
            '② 按下新功能键，自动写入键盘',
            '③ 顶部「灯光效果」可配置背光',
            '④ 右上角「按键测试」可检查按键',
        ]
        for line in lines:
            tk.Label(self.help_body, text=line, bg=CARD, fg=TEXT2, font=F(9), anchor='w', justify='left',
                     wraplength=288).pack(fill='x', pady=1)
        for wdg in (head, self.help_title, self.help_arrow):
            wdg.bind('<Button-1>', lambda e: self.toggle_help())

    def _build_test_card(self, parent):
        tk = self.tk
        outer = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        inner = tk.Frame(outer, bg=CARD)
        inner.pack(fill='x', padx=14, pady=(8, 9))
        head = tk.Frame(inner, bg=CARD)
        head.pack(fill='x')
        tk.Label(head, text='按键测试', bg=CARD, fg=TEXT, font=F(11, True)).pack(side='left')
        self.test_progress_lbl = tk.Label(head, text='已测试 0 / 0', bg=CARD, fg=ACCENT, font=F(10, True))
        self.test_progress_lbl.pack(side='right')
        self.test_bar = tk.Canvas(inner, height=8, bg=CARD, highlightthickness=0, bd=0)
        self.test_bar.pack(fill='x', pady=(7, 7))
        self.test_bar.bind('<Configure>', lambda e: self._update_test_card())
        tk.Label(inner, text='按过的键会保持常亮，点得越多颜色越深；没测过的键保持初始样式。\n测试期间键盘输入已被拦截，不会弹出输入法；请用鼠标点右上角「结束测试」退出。',
                 bg=CARD, fg=MUTED, font=F(9), justify='left', anchor='w', wraplength=280).pack(fill='x')
        row = tk.Frame(inner, bg=CARD)
        row.pack(fill='x', pady=(7, 0))
        tk.Button(row, text='重置标记', font=F(9), relief='flat', bg=BTN_BG, fg=TEXT2, activebackground=BTN_HOVER,
                  activeforeground=TEXT, padx=10, pady=3, cursor='hand2', bd=0, command=self.on_reset_test_marks).pack(side='left')
        self.test_card = outer
        self._update_test_card()

    def on_reset_test_marks(self):
        self.test_counts = {}
        self.pressed_coords = set()
        self.last_pressed_info = None
        self.redraw()
        self._update_test_card()
        self.flash_note.config(text='已重置测试标记')

    def _update_test_card(self):
        if not hasattr(self, 'test_progress_lbl'):
            return
        try:
            present = [s[0] for s in layout_geometry(self.cfg['layout'])]
            total = len(present)
            tested = sum(1 for s in present if self.test_counts.get(s, 0) > 0)
            self.test_progress_lbl.config(text='已测试 %d / %d 键' % (tested, total))
            cv = self.test_bar
            cv.delete('all')
            w = max(10, cv.winfo_width())
            h = 8
            self._round_rect_on(cv, 0, 1, w, h - 1, 4, fill=BORDER, outline='')
            if tested > 0:
                ratio = tested / float(max(1, total))
                self._round_rect_on(cv, 0, 1, max(8, int(w * ratio)), h - 1, 4, fill=ACCENT, outline='')
        except Exception:
            pass

    def _round_rect_on(self, cv, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return cv.create_polygon(pts, smooth=True, splinesteps=10, **kw)

    def _apply_help_state(self):
        if not hasattr(self, 'help_body'):
            return
        if getattr(self, 'help_open', False):
            self.help_arrow.config(text='收起 ▴')
            self.help_body.pack(fill='x', padx=14, pady=(0, 6))
        else:
            self.help_arrow.config(text='展开 ▾')
            self.help_body.pack_forget()
        try:
            self.root.after_idle(self._update_scrollbar)
        except Exception:
            pass

    def toggle_help(self):
        self.help_open = not getattr(self, 'help_open', False)
        self._apply_help_state()
        try:
            self.ui_state['help_open'] = self.help_open
            save_json_file(UI_STATE_PATH, self.ui_state)
        except Exception:
            pass

    def _on_right_canvas_configure(self, e):
        try:
            self.right_canvas.itemconfigure(self._right_win, width=e.width)
            self.root.after_idle(self._update_scrollbar)
        except Exception:
            pass

    def _update_scrollbar(self):
        try:
            if not hasattr(self, 'right_canvas') or not self.right_canvas.winfo_exists():
                return
            w = max(1, self.right_canvas.winfo_width())
            h = max(1, self.right_canvas.winfo_height())
            ih = self.right_inner.winfo_reqheight()
            self.right_canvas.configure(scrollregion=(0, 0, w, max(h, ih)))
            need = ih > h + 1
            if need != self._sb_shown:
                self._sb_shown = need
                if need:
                    self.right_sb.grid(row=0, column=1, sticky='ns')
                else:
                    self.right_sb.grid_remove()
                    self.right_canvas.yview_moveto(0)
        except Exception:
            pass

    def _on_mousewheel(self, e):
        try:
            w = self.root.winfo_containing(e.x_root, e.y_root)
            target = None
            p = w
            while p is not None:
                if p is self.right_canvas or p is self.right_inner:
                    if getattr(self, '_sb_shown', False):
                        target = self.right_canvas
                    break
                if p is getattr(self, 'light_canvas', None) or p is getattr(self, 'light_inner', None):
                    if getattr(self, '_light_sb_shown', False):
                        target = self.light_canvas
                    break
                p = getattr(p, 'master', None)
            if target is None:
                return
            delta = -1 if getattr(e, 'delta', 0) > 0 else 1
            target.yview_scroll(delta * 2, 'units')
        except Exception:
            pass

    def _card(self, parent, title):
        tk = self.tk
        outer = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        outer.pack(fill='x', pady=(0, 4))
        tk.Label(outer, text=title, bg=CARD, fg=MUTED, font=F(9, True)).pack(anchor='w', padx=14, pady=(5, 0))
        inner = tk.Frame(outer, bg=CARD)
        inner.pack(fill='x', padx=14, pady=(2, 6))
        return inner

    # ---- 界面刷新
    def layer_name(self, i):
        names = self.cfg.get('layer_names') or DEFAULT_LAYER_NAMES
        if 0 <= i < len(names) and names[i]:
            return names[i]
        return DEFAULT_LAYER_NAMES[i]

    def tab_text(self, i):
        nm = self.layer_name(i)
        if len(nm) > 5:
            nm = nm[:4] + '…'
        return '%d %s' % (i, nm)

    def refresh_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.config(text=self.tab_text(i))
            if i == self.layer:
                b.config(bg=ACCENT, fg='white', activebackground=ACCENT, activeforeground='white')
            else:
                b.config(bg=TAB_OFF_BG, fg=TAB_OFF_FG, activebackground=TAB_OFF_HOVER, activeforeground=TEXT)

    def refresh_info(self):
        i = self.layer
        nm = self.layer_name(i)
        if i == 0:
            d = '当前是「%s」：平时直接使用的键位。' % nm
        elif i == 1:
            d = '当前是「%s」：按住 Fn（空格右侧 MO(1) 键）时生效。' % nm
        else:
            d = '当前是「%s」（第 %d 层）。在某个键上设 MO(%d) / TG(%d) / TO(%d) 可进入。' % (nm, i + 1, i, i, i)
        self.layer_desc.config(text=d)
        if i == 0:
            self.btn_copy.config(state='disabled', text='不可复制')
        else:
            self.btn_copy.config(state='normal', text='复制上一层')
        if self.selected_slot is None:
            self.sel_title.config(text='还没有选择键位')
            self._show_sel_desc(False)
        else:
            slot = self.selected_slot
            code = self.cfg['layers'][self.layer][slot]
            r, c = SLOT_MATRIX[slot]
            self.sel_title.config(text='%s 键 · 矩阵 [%d,%d]' % (LEGENDS[slot], r, c))
            self.sel_desc.config(text='当前：%s（%s）' % (kc_label(code), kc_desc(code)))
            self._show_sel_desc(True)

    def _show_sel_desc(self, show):
        if show and not self._sel_desc_shown:
            self.sel_desc.pack(fill='x', pady=(3, 0))
            self._sel_desc_shown = True
        elif not show and self._sel_desc_shown:
            self.sel_desc.pack_forget()
            self._sel_desc_shown = False

    def apply_config_to_ui(self):
        name = dict(LAYOUT_NAMES).get(self.cfg['layout'], LAYOUT_NAMES[0][1])
        self.layout_var.set(name)
        self.selected_slot = None
        self.refresh_tabs()
        self.redraw()
        self.refresh_info()

    # ---- 键盘绘制
    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(pts, smooth=True, splinesteps=10, **kw)

    def redraw(self):
        c = self.canvas
        c.delete('all')
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 60 or h < 60:
            return
        geom = layout_geometry(self.cfg['layout'])
        pad = 24
        unit = min((w - 2 * pad) / 15.0, (h - 2 * pad) / 5.0)
        if unit <= 0:
            return
        ox = (w - unit * 15) / 2.0
        oy = (h - unit * 5) / 2.0
        gap = max(2.0, unit * 0.05)
        self.key_rects = []
        for slot, x, y, kw, kh in geom:
            x1 = ox + x * unit + gap
            y1 = oy + y * unit + gap
            x2 = ox + (x + kw) * unit - gap
            y2 = oy + (y + kh) * unit - gap
            self.key_rects.append((slot, x1, y1, x2, y2))
            code = self.cfg['layers'][self.layer][slot]
            label = kc_label(code)
            bg, fg, border = key_colors(code)
            width = 1.2
            coord = SLOT_MATRIX[slot]
            pressed = self.test_mode and coord in self.pressed_coords
            cnt = self.test_counts.get(slot, 0) if self.test_mode else 0
            if self.test_mode and cnt > 0:
                # 按键测试：测过的键保持常亮，按点击次数逐级加深；按下的瞬间用亮色描边 + 白字反馈
                bg, fg, border = test_key_colors(cnt)
                width = 1.6
                if pressed:
                    bg, fg, border = ACCENT, '#FFFFFF', '#FFFFFF'
                    width = 3.0
            elif slot == self.selected_slot:
                # 选中只画细描边，不改键帽底色，避免突兀的常亮块
                border = ACCENT
                width = 2.0
            elif slot == self.hover_slot:
                border = KEY_HOVER_BORDER
                width = 1.8
            self._round_rect(x1, y1, x2, y2, min(10, unit * 0.16), fill=bg, outline=border, width=width)
            leg = LEGENDS[slot]
            if pressed:
                pr, pc = coord
                leg = '[%d,%d]' % (pr, pc)
                show_leg = True
            else:
                show_leg = (leg != label)
            if show_leg:
                if self.test_mode and cnt > 0:
                    leg_fill = fg
                    leg_bold = True if pressed else False
                else:
                    leg_fill = LEGEND_FG
                    leg_bold = False
                fs_leg = max(8, int(unit * 0.14))
                c.create_text(x1 + max(4, unit * 0.08), y1 + max(3, unit * 0.06), text=leg, anchor='nw',
                              fill=leg_fill,
                              font=('Microsoft YaHei UI', -fs_leg, 'bold' if leg_bold else 'normal'))
            vw = sum(2 if ord(ch) >= 0x2E80 else 1 for ch in label) or 1
            fs = int(unit * 0.30)
            fs_w = int((kw * unit * 0.76) / (vw * 0.62))
            fs = max(9, min(fs, fs_w, 22))
            cy = (y1 + y2) / 2.0 + (unit * 0.07 if show_leg else 0.0)
            c.create_text((x1 + x2) / 2.0, cy, text=label, fill=fg,
                          font=('Microsoft YaHei UI', -fs, 'bold'))
            if self.test_mode and cnt > 0:
                fs_b = max(7, int(unit * 0.13))
                c.create_text(x2 - max(4, unit * 0.07), y2 - max(3, unit * 0.05), text='×%d' % cnt, anchor='se',
                              fill=fg, font=('Microsoft YaHei UI', -fs_b, 'bold'))

    def _hit(self, x, y):
        for slot, x1, y1, x2, y2 in reversed(self.key_rects):
            if x1 <= x <= x2 and y1 <= y <= y2:
                return slot
        return None

    def on_motion(self, e):
        if self.test_mode:
            return
        s = self._hit(e.x, e.y)
        if s != self.hover_slot:
            self.hover_slot = s
            self.canvas.config(cursor='hand2' if s is not None else '')
            self.redraw()

    def on_leave(self, e):
        if self.hover_slot is not None:
            self.hover_slot = None
            self.redraw()

    def on_click(self, e):
        if self.busy or self.test_mode:
            return
        s = self._hit(e.x, e.y)
        if s is None:
            return
        self.open_editor(s)

    # ---- 内嵌按键编辑侧栏（非弹窗）
    def open_editor(self, slot):
        if self.busy or self.test_mode:
            return
        if getattr(self, 'view', 'keys') != 'keys':
            self.switch_view('keys')
        if self.editor is not None:
            try:
                self.editor.destroy()
            except Exception:
                pass
            self.editor = None
        self.selected_slot = slot
        self._dialog_open = True
        try:
            self.right_bottom.pack_forget()
            self.right_area.pack_forget()
            self.right_col.config(width=440)
            self.editor = KeyEditor(self.right_col, self, slot)
            self.editor.frame.pack(fill='both', expand=True)
        except Exception:
            self.editor = None
            self._dialog_open = False
        self.redraw()
        self.refresh_info()

    def close_editor(self):
        ed = self.editor
        self.editor = None
        self._dialog_open = False
        if ed is not None:
            try:
                ed.destroy()
            except Exception:
                pass
        self.selected_slot = None
        try:
            self.right_col.config(width=330)
            self.right_area.pack(side='top', fill='both', expand=True)
            self.right_bottom.pack(side='bottom', fill='x')
            self.root.after_idle(self._update_scrollbar)
        except Exception:
            pass
        self.redraw()
        self.refresh_info()

    def apply_key_edit(self, slot, code):
        old = self.cfg['layers'][self.layer][slot]
        if code == old:
            self.close_editor()
            self.flash_note.config(text='未修改：%s 键仍是 %s' % (LEGENDS[slot], kc_label(code)))
            return
        self.cfg['layers'][self.layer][slot] = code
        self.flash_note.config(text='已修改：%s 键 → %s' % (LEGENDS[slot], kc_label(code)))
        self.save_config()
        self.close_editor()
        self.refresh_tabs()
        self.redraw()
        self.refresh_info()

    # ---- 交互
    def set_layer(self, i):
        if i == self.layer:
            return
        if self.editor is not None:
            self.close_editor()
        self.layer = i
        self.selected_slot = None
        self.refresh_tabs()
        self.redraw()
        self.refresh_info()
        try:
            self.ui_state['layer'] = int(i)
            save_json_file(UI_STATE_PATH, self.ui_state)
        except Exception:
            pass

    def on_layout_selected(self, _=None):
        name = self.layout_var.get()
        lid = None
        for l, n in LAYOUT_NAMES:
            if n == name:
                lid = l
                break
        if self.test_mode:
            self.layout_var.set(dict(LAYOUT_NAMES).get(self.cfg['layout'], LAYOUT_NAMES[0][1]))
            self.flash_note.config(text='按键测试中不能切换配列，请先结束测试')
            return
        if lid is None or lid == self.cfg['layout']:
            return
        if self.editor is not None:
            self.close_editor()
        self.cfg['layout'] = lid
        self.selected_slot = None
        self.flash_note.config(text='配列已切换：%s' % name)
        self.save_config()
        self.redraw()
        self.refresh_info()

    def rename_layer(self, i):
        cur = self.layer_name(i)
        self._dialog_open = True
        try:
            dlg = RenameDialog(self.root, i, cur, DEFAULT_LAYER_NAMES[i])
            self.root.wait_window(dlg.win)
        finally:
            self._dialog_open = False
        if dlg.result is None:
            return
        nm = dlg.result
        self.cfg['layer_names'][i] = nm
        self.save_config()
        self.refresh_tabs()
        self.refresh_info()
        self.flash_note.config(text='第 %d 层已改名为「%s」' % (i + 1, nm))

    def on_rename_layer(self):
        self.rename_layer(self.layer)

    def on_copy_prev(self):
        i = self.layer
        if i == 0:
            return
        if not self.tk.messagebox.askyesno('复制上一层', '把上一层（%s）的键位复制到当前层（%s），并覆盖当前层设置？'
                                          % (self.layer_name(i - 1), self.layer_name(i)), parent=self.root):
            return
        self.cfg['layers'][i] = list(self.cfg['layers'][i - 1])
        self.flash_note.config(text='已把 %s 复制到 %s' % (self.layer_name(i - 1), self.layer_name(i)))
        self.save_config()
        self.refresh_tabs()
        self.redraw()
        self.refresh_info()

    def on_clear_layer(self):
        i = self.layer
        tip = '基础层会全部变成空键（×）。' if i == 0 else '本层键位会全部变成透明（▽），即沿用下层。'
        if not self.tk.messagebox.askyesno('清空本层', '确定清空当前层（%s）的所有键位吗？\n%s' % (self.layer_name(i), tip), parent=self.root):
            return
        fill = 0x0000 if i == 0 else 0x0001
        self.cfg['layers'][i] = [fill] * 67
        self.flash_note.config(text='已清空 %s' % self.layer_name(i))
        self.save_config()
        self.refresh_tabs()
        self.redraw()
        self.refresh_info()

    def on_export(self):
        path = self.tk.filedialog.asksaveasfilename(parent=self.root, title='导出配置', defaultextension='.json',
                                                    initialfile='xd60-keymap.json', filetypes=[('配置文件', '*.json')])
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=1)
            self.flash_note.config(text='配置已导出：%s' % os.path.basename(path))
        except Exception as e:
            self.tk.messagebox.showerror('导出失败', str(e), parent=self.root)

    def on_import(self):
        path = self.tk.filedialog.askopenfilename(parent=self.root, title='导入配置', filetypes=[('配置文件', '*.json')])
        if not path:
            return
        try:
            with open(path, 'r', encoding='utf-8') as f:
                cfg = normalize_config(json.load(f))
            if cfg is None:
                raise ValueError('文件内容不是有效的配置')
        except Exception as e:
            self.tk.messagebox.showerror('导入失败', '无法读取这个配置文件：\n%s' % e, parent=self.root)
            return
        if self.editor is not None:
            self.close_editor()
        self.cfg = cfg
        self.light_state = normalize_light(cfg.get('light'))
        self.light_dirty = True
        self.apply_config_to_ui()
        self._refresh_light_ui()
        self.flash_note.config(text='已导入配置：%s' % os.path.basename(path))
        self.save_config()
        self._apply_light_state()

    def on_reset(self):
        if not self.tk.messagebox.askyesno('恢复默认', '确定把所有层、配列和灯光恢复成默认设置吗？\n（Classic 键位，Del/End 对调版）当前修改会丢失。',
                                           parent=self.root):
            return
        if self.editor is not None:
            self.close_editor()
        self.cfg = default_config()
        self.light_state = normalize_light(self.cfg.get('light'))
        self.light_dirty = True
        self.apply_config_to_ui()
        self._refresh_light_ui()
        self.flash_note.config(text='已恢复默认设置')
        self.save_config()
        self._apply_light_state()

    # ---- 设备状态与线程消息
    def post(self, fn, *args):
        self.q.put((fn, args))

    def _pump(self):
        try:
            while True:
                fn, args = self.q.get_nowait()
                try:
                    fn(*args)
                except Exception:
                    pass
        except queue.Empty:
            pass
        try:
            self.root.after(80, self._pump)
        except Exception:
            pass

    def start_monitor(self):
        def loop():
            last = None
            while not self.stop_flag:
                st = usb_status()
                if st != last:
                    last = st
                    self.post(self.update_device, st)
                time.sleep(2.0)
        threading.Thread(target=loop, daemon=True).start()

    def update_device(self, st):
        self.device_state = st
        if st == 'dfu':
            self.kb_layer = None
            self.last_kb_layer = None
            self.kb_live = None
            self.kb_light = None
            self._light_busy = False
            self.dev_lbl.config(text='● 烧录模式（DFU）· 可以烧录', fg=AMBER)
        elif st == 'kbd':
            if self.kb_layer is not None:
                self.dev_lbl.config(text='● 已连接：XD60 键盘 · 当前层 %d %s'
                                    % (self.kb_layer, self.layer_name(self.kb_layer)), fg=GREEN)
            else:
                self.dev_lbl.config(text='● 已连接：XD60 键盘', fg=GREEN)
            if getattr(self, 'kb_live', None) and not self.busy and not self._reading_cfg:
                self.request_live_sync()
            else:
                self.refresh_sync_status()
        else:
            self.kb_layer = None
            self.last_kb_layer = None
            self.kb_live = None
            self.kb_light = None
            self._light_busy = False
            self.dev_lbl.config(text='● 未检测到键盘', fg=DEV_OFF)
            self.refresh_sync_status()
        self._refresh_light_ui()

    # ---- raw HID 层级同步
    def _hid_event_from_thread(self, kind, value):
        self.post(self._on_hid_event, kind, value)

    def _on_hid_event(self, kind, value):
        if kind == 'conn':
            if not value:
                if self.test_mode:
                    self._exit_test(show_note=True, note='键盘已断开，已退出按键测试')
                self.kb_live = None
                self.kb_light = None
                self._light_busy = False
                self._live_busy = False
                self._live_target = None
                self._live_slots = None
                self.refresh_sync_status()
                self._refresh_light_ui()
            return
        if kind == 'caps':
            live = bool(value and (value.get('flags', 0) & 0x01) and value.get('layers') == LAYERS)
            kb_light = bool(value and (value.get('flags', 0) & 0x02))
            self.kb_live = live
            self.kb_light = kb_light
            self._live_warned = False
            if live:
                if self.flash_snapshot is None and not self._reading_cfg and not self._auto_adopt:
                    # 第一次连接且本地没有键盘快照：直接读取键盘里的配置（像 VIA 一样以键盘为准）
                    self._auto_adopt = True
                    self._reading_cfg = True
                    if self.layer_sync is not None:
                        self.layer_sync.request_keymap()
                else:
                    self.request_live_sync()
            if kb_light and self.layer_sync is not None:
                if self.light_dirty:
                    self._light_busy = True
                    self.layer_sync.request_light_set(dict(self.light_state))
                else:
                    self.layer_sync.request_light_get()
            elif not kb_light:
                self._light_busy = False
            self.refresh_sync_status()
            self._refresh_light_ui()
            return
        if kind == 'light':
            self._on_light_state(value)
            return
        if kind == 'light_set':
            self._on_light_result(value)
            return
        if kind == 'live':
            self._on_live_result(value)
            return
        if kind == 'keys':
            if self.test_mode and value:
                self._handle_test_events(value)
            return
        if kind == 'testfail':
            if self.test_mode:
                self._exit_test(show_note=False)
                self.flash_note.config(text='键盘没有响应按键测试：固件较旧，请先烧录一次')
                self.tk.messagebox.showwarning(
                    '按键测试不可用',
                    '键盘没有响应按键测试命令。\n\n键盘里可能还是旧固件，请先点一次「烧录固件到键盘」更新固件，再使用按键测试。',
                    parent=self.root)
            return
        if kind == 'keymap':
            if self._reading_cfg:
                self._reading_cfg = False
                self._on_keymap_read(value)
            return
        if kind != 'layer':
            return
        try:
            layer = int(value)
        except Exception:
            return
        if not (0 <= layer < LAYERS):
            return
        changed = (layer != self.last_kb_layer)
        first = (self.last_kb_layer is None)
        self.kb_layer = layer
        self.last_kb_layer = layer
        # 第一次收到层级只作为基准（不覆盖上次保存/手动选中的层），之后键盘切层才跟随；按键测试时不抢层
        if changed and not first and not self._dialog_open and not self.test_mode:
            self.set_layer(layer)
        if self.device_state == 'kbd':
            self.update_device('kbd')

    # ---- 按键测试模式
    def _style_test_btn(self):
        b = getattr(self, 'test_btn', None)
        if b is None:
            return
        if getattr(self, 'test_mode', False):
            b.config(text='结束测试', bg=ACCENT, fg='white', activebackground=ACCENT_HOVER, activeforeground='white')
        else:
            b.config(text='按键测试', bg=CARD, fg=TEXT2, activebackground=BTN_BG, activeforeground=TEXT)

    def on_toggle_test(self):
        if self.busy:
            return
        if self.test_mode:
            self._exit_test()
        else:
            self._enter_test()

    def _enter_test(self):
        if self.busy:
            return
        if getattr(self, 'view', 'keys') != 'keys':
            self.switch_view('keys')
        if self.editor is not None:
            self.close_editor()
        self.test_mode = True
        self.pressed_coords = set()
        self.test_counts = {}
        self.last_pressed_info = None
        self._style_test_btn()
        hook_ok = self._install_test_guard()
        self._ime_associate(False)
        try:
            self.root.focus_force()
        except Exception:
            pass
        if hasattr(self, 'test_card'):
            try:
                self.test_card.pack(fill='x', pady=(0, 4), before=self.help_outer)
            except Exception:
                pass
            self._update_test_card()
        if self.layer_sync is not None:
            self.layer_sync.set_test_mode(True)
        if usb_status() == 'kbd':
            msg = '按键测试中：按键盘任意键 · 输入法已关闭、键盘输入已拦截 · 用鼠标点「结束测试」退出'
            if not hook_ok:
                msg = '按键测试中：按键盘任意键（键盘拦截未生效，请用鼠标结束测试）'
            self.flash_note.config(text=msg)
        else:
            self.flash_note.config(text='按键测试已开启，但当前没有检测到键盘')
        self.redraw()

    def _exit_test(self, show_note=True, note=None):
        was = self.test_mode
        self.test_mode = False
        self._remove_test_guard()
        self._ime_associate(True)
        self.pressed_coords = set()
        self.test_counts = {}
        self.last_pressed_info = None
        if hasattr(self, 'test_card'):
            try:
                self.test_card.pack_forget()
            except Exception:
                pass
        if self.layer_sync is not None:
            self.layer_sync.set_test_mode(False)
        self._style_test_btn()
        self.redraw()
        if was and show_note:
            self.flash_note.config(text=note or '已退出按键测试')
        # 测试期间可能按过切层键，退出后把界面同步到键盘当前所在层
        if was and self.kb_layer is not None and self.kb_layer != self.layer and not self._dialog_open:
            self.set_layer(self.kb_layer)

    # ---- 按键测试：拦截系统键盘输入 & 关闭输入法，避免弹出输入法 / 误输入
    def _install_test_guard(self):
        try:
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            user32.SetWindowsHookExW.restype = ctypes.c_void_p
            user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD]
            user32.CallNextHookEx.restype = ctypes.c_ssize_t
            user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]
            user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
            self._test_user32 = user32
            HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)
            self._test_hook_proc = HOOKPROC(self._test_hook_cb)
            self._test_hook = user32.SetWindowsHookExW(13, ctypes.cast(self._test_hook_proc, ctypes.c_void_p), None, 0)
            return bool(self._test_hook)
        except Exception:
            self._test_hook = None
            return False

    def _test_hook_cb(self, ncode, wparam, lparam):
        # 测试期间吞掉所有键盘按下/松开事件：系统、输入法、其它窗口都收不到；
        # 键盘自身的矩阵事件走 raw HID 上报，不受影响
        if ncode == 0 and wparam in (0x0100, 0x0101, 0x0104, 0x0105):
            return 1
        try:
            return self._test_user32.CallNextHookEx(None, ncode, wparam, lparam)
        except Exception:
            return 0

    def _remove_test_guard(self):
        if getattr(self, '_test_hook', None):
            try:
                self._test_user32.UnhookWindowsHookEx(self._test_hook)
            except Exception:
                pass
            self._test_hook = None

    def _ime_associate(self, restore):
        """测试期间解除本窗口的输入法上下文（IME），退出时恢复，确保不会弹出候选框"""
        try:
            imm32 = ctypes.windll.imm32
            imm32.ImmAssociateContext.restype = ctypes.c_void_p
            imm32.ImmAssociateContext.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            if restore:
                if getattr(self, '_old_imc', None):
                    hwnd = getattr(self, '_ime_hwnd', None) or 0
                    imm32.ImmAssociateContext(ctypes.c_void_p(int(hwnd)), ctypes.c_void_p(int(self._old_imc)))
                    self._old_imc = None
            else:
                hwnd = 0
                try:
                    fr = self.root.wm_frame()
                    hwnd = int(fr, 16) if isinstance(fr, str) else int(fr)
                except Exception:
                    hwnd = int(self.root.winfo_id())
                if not hwnd:
                    return
                self._ime_hwnd = hwnd
                old = imm32.ImmAssociateContext(ctypes.c_void_p(hwnd), None)
                self._old_imc = int(old) if old else None
        except Exception:
            pass

    def _slot_at_matrix(self, r, c):
        present = {s[0] for s in layout_geometry(self.cfg['layout'])}
        for slot, rc in SLOT_MATRIX.items():
            if rc == (r, c) and slot in present:
                return slot
        return None

    def _handle_test_events(self, evs):
        info = None
        for r, c, pressed in evs:
            r, c = int(r), int(c)
            key = (r, c)
            if pressed:
                if key not in self.pressed_coords:
                    self.pressed_coords.add(key)
                    slot = self._slot_at_matrix(r, c)
                    if slot is not None:
                        self.test_counts[slot] = self.test_counts.get(slot, 0) + 1
                    info = (r, c, slot)
            else:
                self.pressed_coords.discard(key)
        if info is not None:
            r, c, slot = info
            self.last_pressed_info = (r, c, slot)
            nm = LEGENDS[slot] if slot is not None else '当前配列没有的位置'
            cnt = self.test_counts.get(slot, 0) if slot is not None else 0
            self.flash_note.config(text='按下：%s · 矩阵 [%d,%d] · 第 %d 次' % (nm, r, c, cnt))
            self._update_test_card()
        self.redraw()

    # ---- 从键盘读回配置
    def on_read_keyboard(self):
        if self.busy or self._reading_cfg:
            return
        if usb_status() != 'kbd':
            self.tk.messagebox.showwarning(
                '没有检测到键盘',
                '从键盘读回配置需要键盘以正常模式连接（不能处于烧录模式）。\n请检查 USB 线后重试。',
                parent=self.root)
            return
        if not self.tk.messagebox.askyesno(
                '从键盘读回配置',
                '将读取键盘里的 6 层键位，并替换当前配置（还没写入的修改会被覆盖）。\n\n确定继续吗？',
                parent=self.root):
            return
        if self.test_mode:
            self._exit_test(show_note=False)
        if self.editor is not None:
            self.close_editor()
        self._auto_adopt = False
        self._reading_cfg = True
        self.flash_note.config(text='正在从键盘读取配置…')
        if self.layer_sync is not None:
            self.layer_sync.request_keymap()

    def _detect_layout(self, mat):
        """按读回的键位表判断当前配列：不存在的位置在固件里应为 0，底层尽量避免出现空键"""
        cur = self.cfg.get('layout', '65key')
        all_cells = set(SLOT_MATRIX.values())
        best = None
        for lid, _name in LAYOUT_NAMES:
            present = {s[0] for s in layout_geometry(lid)}
            cells = {SLOT_MATRIX[s] for s in present}
            bad_absent = 0
            for (r, c) in all_cells - cells:
                if mat(0, r, c) != 0x0000:
                    bad_absent += 1
            bad_present = 0
            for (r, c) in cells:
                if mat(0, r, c) == 0x0000:
                    bad_present += 1
            key = (bad_absent, bad_present, -len(present), 0 if lid == cur else 1)
            if best is None or key < best[0]:
                best = (key, lid, bad_present)
        if best and best[0][0] == 0 and best[0][1] <= 1:
            return best[1]
        return cur

    def _on_keymap_read(self, data):
        auto = getattr(self, '_auto_adopt', False)
        self._auto_adopt = False
        need = LAYERS * MATRIX_SIZE * 2
        if not data or len(data) < need:
            self.flash_note.config(text='从键盘读取配置失败')
            self.refresh_sync_status()
            if not auto:
                self.tk.messagebox.showerror(
                    '读取失败',
                    '键盘没有返回配置数据。\n\n可能原因：\n· 键盘里的固件较旧——请先点一次「烧录固件到键盘」更新固件\n· USB 线松动，请检查后重试',
                    parent=self.root)
            return
        # 键盘动态键位表（EEPROM / QMK dynamic_keymap_get_buffer）按大端存放键码：高字节在前
        vals = struct.unpack_from('>%dH' % (LAYERS * MATRIX_SIZE), data, 0)

        def mat(L, r, c):
            return vals[L * MATRIX_SIZE + r * COLS + c] & 0xFFFF

        layout = self._detect_layout(mat)
        layers = []
        for L in range(LAYERS):
            row = []
            for s in range(67):
                r, c = SLOT_MATRIX[s]
                row.append(mat(L, r, c))  # 键盘 EEPROM 里 67 个 LAYOUT_all 位置都有真实值，全部读回
            layers.append(row)
        cfg = {'version': 1, 'layout': layout, 'layers': layers,
               'layer_names': list(self.cfg.get('layer_names') or DEFAULT_LAYER_NAMES),
               'light': dict(normalize_light(self.cfg.get('light')))}
        self.cfg = normalize_config(cfg) or cfg
        # 键盘里现在正是这份键位，把键盘快照对齐（time=0 -> 显示「已与键盘同步」）
        rec = {'time': 0, 'layout': layout, 'layers': [list(r) for r in self.cfg['layers']]}
        if save_json_file(FLASH_SNAPSHOT_PATH, rec):
            self.flash_snapshot = rec
        self.apply_config_to_ui()
        self.save_config()
        lname = dict(LAYOUT_NAMES).get(layout, layout)
        self.flash_note.config(text=('已读取键盘当前配置（%s）' if auto else '已从键盘读回配置（%s）') % lname)
        self.refresh_sync_status()
        if not auto:
            self.tk.messagebox.showinfo(
                '读取成功',
                '已从键盘读回 6 层键位，当前配置已更新。\n识别到的配列：%s\n\n现在可以修改或直接使用。' % lname,
                parent=self.root)

    # ---- 烧录
    def on_flash(self):
        if self.busy:
            return
        if self._reading_cfg:
            self.flash_note.config(text='正在从键盘读取配置，请稍候再烧录')
            return
        if self._live_busy:
            self.flash_note.config(text='正在写入键盘，请稍候再烧录固件')
            return
        if self.test_mode:
            self._exit_test(show_note=False)
        if self.editor is not None:
            self.close_editor()
        # 烧录前先检查层级入口，避免烧完进得去出不来
        trapped, unreachable = check_layers(self.cfg)
        if trapped or unreachable:
            fixes = {}
            for t in trapped:
                for s, v in (t.get('fix') or {}).items():
                    fixes.setdefault(t['layer'], {})[s] = v
            self._dialog_open = True
            try:
                dlg = LayerCheckDialog(self.root, trapped, unreachable, all(t.get('has_fix') for t in trapped))
                self.root.wait_window(dlg.win)
            finally:
                self._dialog_open = False
            if dlg.result == 'fix':
                for L, mp in fixes.items():
                    for s, v in mp.items():
                        self.cfg['layers'][L][s] = v
                self.save_config(push_live=False)
                self.refresh_tabs()
                self.redraw()
                self.refresh_info()
                still, _ = check_layers(self.cfg)
                if still:
                    self.tk.messagebox.showwarning('还需手动处理', '自动修复后仍有层级入口问题，请检查后再烧录：\n\n'
                                                   + '\n'.join(r for t in still for r in t['reasons']), parent=self.root)
                    self.flash_note.config(text='已自动修复部分问题，请检查后再烧录')
                    return
                self.flash_note.config(text='已自动修复层级入口，继续烧录…')
            elif dlg.result == 'continue':
                pass
            else:
                self.flash_note.config(text='已取消烧录：请先处理层级入口问题')
                return
        cfg_snap = {'layout': self.cfg['layout'], 'layers': [list(x) for x in self.cfg['layers']]}
        try:
            img = build_image(cfg_snap, self.base_img)
        except Exception as e:
            self.tk.messagebox.showerror('生成固件失败', str(e), parent=self.root)
            return
        self.busy = True
        self.flash_btn.config(state='disabled', text='正在烧录…')
        self.flash_note.config(text='正在准备…')
        threading.Thread(target=self._flash_worker, args=(img, cfg_snap), daemon=True).start()

    def _flash_worker(self, img, snap=None):
        tmp = os.path.join(tempfile.gettempdir(), 'xd60_custom_build.hex')
        try:
            write_ihex(img, tmp)
            if not os.path.exists(DFU_PROG):
                self.post(self._flash_finish, False, '找不到烧录工具 tools\\dfu-programmer.exe，请确认程序文件夹完整。')
                return
            st = usb_status()
            if st == 'none':
                self.post(self._flash_finish, False, '没有检测到键盘。\n\n请确认 USB 线已接好，然后重新点「烧录到键盘」。')
                return
            if st != 'dfu':
                cancel = [False]
                self.post(self._show_dfu_dialog, cancel)
                deadline = time.time() + 120
                entered = False
                while time.time() < deadline:
                    if cancel[0] or self.stop_flag:
                        break
                    if usb_status() == 'dfu':
                        entered = True
                        break
                    time.sleep(0.35)
                self.post(self._close_dfu_dialog)
                if cancel[0]:
                    self.post(self._flash_finish, False, '已取消烧录。')
                    return
                if not entered:
                    self.post(self._flash_finish, False,
                              '等待超时：键盘没有进入烧录模式。\n\n请再试一次：按住 Fn 再按 Esc；如果没反应，用针短按 PCB 背面的 Reset 键。')
                    return
            r = run_dfu(['erase', '--force'])
            if r.returncode != 0:
                self.post(self._flash_finish, False, '擦除失败：\n' + ((r.stderr or r.stdout or '').strip()[-400:]))
                return
            r = run_dfu(['flash', '--force', tmp])
            if r.returncode != 0:
                self.post(self._flash_finish, False, '写入失败：\n' + ((r.stderr or r.stdout or '').strip()[-400:]))
                return
            verified = False
            try:
                r = run_dfu(['read', '--force'], timeout=60)
                if r.returncode == 0:
                    verified = (parse_ihex(r.stdout) == img)
            except Exception:
                verified = False
            try:
                run_dfu(['launch'], timeout=20)
            except Exception:
                pass
            if verified:
                self.post(self._flash_finish, True, '烧录成功！\n\n固件已写入并通过整片回读校验，键盘会重新连接。\n现在可以测试你的新键位了。', snap)
            else:
                self.post(self._flash_finish, True, '固件已写入，但回读校验没有通过。\n\n建议再烧录一次；如果仍然提示，请检查 USB 连接或换一根数据线。')
        except subprocess.TimeoutExpired:
            self.post(self._flash_finish, False, '烧录超时，请检查 USB 连接后重试。')
        except Exception as e:
            self.post(self._flash_finish, False, '烧录出错：%s' % e)

    def _flash_finish(self, ok, msg, snap=None):
        self.busy = False
        self.flash_btn.config(state='normal', text='烧录固件到键盘')
        if ok and snap is not None:
            rec = make_flash_snapshot(snap)
            if save_json_file(FLASH_SNAPSHOT_PATH, rec):
                self.flash_snapshot = rec
        self.flash_note.config(text=time.strftime('上次烧录 %H:%M:%S') + (' 成功' if ok else ' 未完成'))
        self.refresh_sync_status()
        if ok:
            self.tk.messagebox.showinfo('烧录完成', msg, parent=self.root)
        else:
            self.tk.messagebox.showerror('烧录未完成', msg, parent=self.root)
        self.update_device(usb_status())

    def _show_dfu_dialog(self, cancel):
        tk = self.tk
        self._dfu_cancel = cancel
        d = tk.Toplevel(self.root)
        self._dfu_dlg = d
        d.title('等待键盘进入烧录模式')
        d.configure(bg=CARD)
        d.resizable(False, False)
        d.transient(self.root)
        d.grab_set()
        try:
            if os.path.exists(ICON_PATH):
                d.iconbitmap(ICON_PATH)
        except Exception:
            pass
        w, h = 480, 255
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - w) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - h) // 2)
        d.geometry('%dx%d+%d+%d' % (w, h, x, y))
        d.protocol('WM_DELETE_WINDOW', lambda: cancel.__setitem__(0, True))
        tk.Label(d, text='请让键盘进入烧录模式', bg=CARD, fg=TEXT, font=F(13, True)).pack(anchor='w', padx=22, pady=(18, 6))
        txt = '1. 在键盘上按住 Fn，再按一下 Esc\n2. 如果没反应：用针短按 PCB 背面的 Reset 键\n3. 键盘停止输入后，程序会自动开始烧录'
        tk.Label(d, text=txt, bg=CARD, fg=TEXT2, font=F(10), justify='left', anchor='w').pack(anchor='w', padx=22)
        pb = self.ttk.Progressbar(d, mode='indeterminate', style='XD.Horizontal.TProgressbar')
        pb.pack(fill='x', padx=22, pady=(16, 12))
        pb.start(12)
        tk.Button(d, text='取消烧录', font=F(10), relief='flat', bg=BTN_BG, fg=TEXT2, activebackground=BTN_HOVER,
                  padx=14, pady=6, cursor='hand2', command=lambda: cancel.__setitem__(0, True)).pack(anchor='e', padx=22)
        d._pb = pb

    def _close_dfu_dialog(self):
        d = self._dfu_dlg
        if d is not None:
            try:
                d.grab_release()
                d.destroy()
            except Exception:
                pass
            self._dfu_dlg = None

    def on_close(self):
        self.stop_flag = True
        if self._dfu_cancel is not None:
            self._dfu_cancel[0] = True
        if getattr(self, 'editor', None) is not None:
            try:
                self.editor.stop_capture()
            except Exception:
                pass
        try:
            self._remove_test_guard()
            self._ime_associate(True)
        except Exception:
            pass
        if self.layer_sync is not None:
            try:
                self.layer_sync.stop()
            except Exception:
                pass
        self.save_config()
        self._save_ui_state()
        try:
            self.root.destroy()
        except Exception:
            pass


# ---------------------------------------------------------------- 入口
def main():
    args = sys.argv[1:]
    if '--export' in args:
        i = args.index('--export')
        out = args[i + 1] if i + 1 < len(args) else 'xd60_custom.hex'
        cfg_path = args[i + 2] if i + 2 < len(args) else CONFIG_PATH
        cfg = default_config()
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    cfg = normalize_config(json.load(f)) or cfg
            except Exception:
                pass
        img = build_image(cfg, load_base())
        write_ihex(img, out)
        sys.stdout.write('written %s (%d bytes)\n' % (out, len(img)))
        return

    import tkinter as tk
    from tkinter import messagebox, filedialog
    tk.messagebox = messagebox
    tk.filedialog = filedialog

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    root = tk.Tk()
    try:
        if os.path.exists(ICON_PATH):
            root.iconbitmap(ICON_PATH)
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
