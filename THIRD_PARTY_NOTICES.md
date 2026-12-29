# 第三方组件与许可说明

本项目（XD60 键盘配置器）整体以 **GNU General Public License v2.0 or later (GPL-2.0-or-later)** 发布，
完整条款见仓库根目录的 [`LICENSE`](LICENSE)。仓库内包含或分发的第三方组件如下：

| 组件 | 位置 | 用途 | 许可 |
| --- | --- | --- | --- |
| QMK Firmware（`8c04f471`，`xiudi/xd60/rev2`） | `base.hex`、`firmware-source/` | 键盘固件基础；本项目在其上增加 8 层键位与 raw HID 扩展 | GPL-2.0-or-later（QMK 源码许可见 QMK 仓库） |
| LUFA | 键盘固件内 | AVR USB 协议栈（随 QMK 使用） | 见 `firmware-source/LICENSE-LUFA.txt` |
| dfu-programmer 1.1.0 | `tools/dfu-programmer.exe`、内嵌于 exe | ATmega32U4 DFU 烧录 | GPL-2.0-or-later；相关许可文本在 `tools/licenses/` |
| libusb 1.0 | `tools/libusb-1.0.dll`、内嵌于 exe | dfu-programmer 的 USB 访问 | LGPL-2.1-or-later；许可文本在 `tools/licenses/libusb/` |
| MSYS2 运行库（libiconv、zlib、zstd、libwinpthread、gcc-libs 等） | `tools/` 同目录 DLL 及 `tools/licenses/` | dfu-programmer 的运行依赖 | 见 `tools/licenses/` 下各自目录 |
| Python 3.12 + Tcl/Tk | 独立 exe 内 | 配置器运行环境 | PSF License / Tcl-Tk License |
| PyInstaller 6.22 | 打包工具（不出现在仓库二进制中，除 exe 引导器外） | 生成单文件 exe | GPL-2.0-or-later with bootloader exception |

## 说明
- `base.hex` 对应的固件源码完整提供于 `firmware-source/`（keymap、灯效头文件、rules.mk 与编译说明）。
  其余 QMK 基础源码请从 QMK Firmware 官方仓库获取对应版本 `8c04f471`。
- `tools/licenses/` 下保留了 dfu-programmer / libusb 及其 MSYS2 依赖的原始许可文件，未做修改。
- 本项目与键盘硬件厂商 xiudi 无隶属关系；XD60 为相应权利人的产品名称。
