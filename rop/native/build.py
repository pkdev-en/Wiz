#!/usr/bin/env python3
"""Build the optional zero-dependency Rust ROP accelerator (rop/native/wiz_rop_accel.*)."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'wiz_rop_accel.rs')
if sys.platform == 'win32':
    OUT = os.path.join(HERE, 'wiz_rop_accel.dll')
elif sys.platform == 'darwin':
    OUT = os.path.join(HERE, 'libwiz_rop_accel.dylib')
else:
    OUT = os.path.join(HERE, 'libwiz_rop_accel.so')


def main():
    rustc = shutil.which('rustc')
    if not rustc:
        print('rustc not found on PATH; pure-Python fallback remains active.', file=sys.stderr)
        sys.exit(1)
    cmd = [rustc, '-O', '--crate-type', 'cdylib', '-C', 'strip=symbols', SRC, '-o', OUT]
    print('Running:', ' '.join(cmd))
    subprocess.check_call(cmd)
    print(f'Built {OUT} ({os.path.getsize(OUT)} bytes)')


if __name__ == '__main__':
    main()
