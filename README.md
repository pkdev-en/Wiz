<div align="center">

# Wiz

**A lightweight, Python-inspired compiler for Casio ClassWiz calculators.**

Write `.wz` programs and compile them into calculator-ready ROM binaries.

![Version](https://img.shields.io/badge/version-1.0%20%7C%20beta-blue?style=for-the-badge)
![Language](https://img.shields.io/badge/language-Python-yellow?style=for-the-badge&logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Casio%20ClassWiz-green?style=for-the-badge)
![License](https://img.shields.io/badge/license-GPL--3.0-6fd12a?style=for-the-badge&labelColor=0b1a06)

</div>

---

## 🚀 Features

- 🐍 **Python-inspired syntax** — functions, loops, conditions and expressions.
- ⚙️ **Native compilation** — generates assembly and `.bin` files.
- 🎯 **Multi-target support** — supports multiple ClassWiz hardware targets.
- 🖥️ **Built-in runtime** — graphics, keyboard input, timing and memory access.
- 🔧 **Assembly toolkit** — integrated assembler, runtime and hardware templates.

---
## 📒 Guide

rewriting…

---

## ⚡ Quick Start

**Requirements:** Python 3.10+

```bash
git clone https://github.com/pkdev-en/Wiz.git
cd Wiz
```

Compile a program:

```bash
python3 core/build.py hello.wz
```

Choose a target:

```bash
python3 core/build.py hello.wz --target cwii
python3 core/build.py hello.wz --target cw
python3 core/build.py hello.wz --target cwapp
```
## 🛠️ Custom ROM (fx-580VN X)

```bash
python3 patcher/custom_rom.py your_mod.ini      # app, menu, SETUP, SHIFT+1 -> mod.bin
python3 core/rop.py lc                          # ROP chain (rop/, hdcompiler, GPL-3.0)
```

## 🎯 Supported Targets

| Target | Chip | Display |
|---|---|---|
| `cwii` | ML620909 | 192 × 64 · 4 shades |
| `cw` | ML620906 | 192 × 63 · Monochrome |
| `cwapp` | ML620906 | Firmware-patched application |

## 💡 Example

```python
def main():
    clear()
    for i in range(0, 64):
        pixel(i, i)
```

Save as `hello.wz`, then compile:

```bash
python3 core/build.py hello.wz
```

## 📁 Project Structure

| File / Folder | Description |
|---|---|
| `core/` | Compiler (`wizc.py`), assembler (`u8asm.py`), `build.py`, `runtime.asm`, `targets.py`, `hdasm.py`, `rop.py` |
| `patcher/` | Custom ROM patchers (`custom_rom.py`, `menu_ext.py`, `patch_menu.py`) |
| `rop/` | `hdcompiler` ROP chain toolchain (`580vnx`, `880btg`, `libcompiler.py`) |
| `models/` | Model-specific helpers (`880btg`) |
| `apps/` | Sample apps (`hello.wz`, `test_all.wz`, `dodge.asm`, ...) |
| `examples/` | Example Wiz programs |
| `tests/` | Compiler tests |
| `tools/` | Development utilities |
| `docs/` | Guides & notes |

## 📷 Screenshot

![hmmmm](docs/image.png)

---

<div align="center">

### 🧪 Built for experimentation

**Wiz** · Casio ClassWiz development toolkit

<sub>Work in progress — hardware compatibility and features may vary by target.</sub>

</div>

