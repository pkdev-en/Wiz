#!/usr/bin/env python3
"""rop.py - chạy hdcompiler (trình biên dịch ROP chain, trong rop/) từ thư mục Wiz.

    python3 rop.py prog.asm [-m 580vnx|880btg] [-f key|hex] [-o out.txt]
"""
import argparse, os, subprocess, sys

ROP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'rop')

ap = argparse.ArgumentParser(description='ROP chain compiler (hdcompiler)')
ap.add_argument('prog', help='file .asm, hoặc tên mẫu trong rop/<model>_ropchain/')
ap.add_argument('-m', '--model', default='580vnx', choices=('580vnx', '880btg'))
ap.add_argument('-f', '--format', default='hex', choices=('hex', 'key'))
ap.add_argument('-o', '--out')
a = ap.parse_args()

path = a.prog
if not os.path.isfile(path):
    path = os.path.join(ROP, a.model + '_ropchain', a.prog + '.asm')
if not os.path.isfile(path):
    sys.exit('error: không thấy %s' % a.prog)
with open(path, 'rb') as src:
    res = subprocess.run([sys.executable, '-B', os.path.join(ROP, a.model, 'compiler_.py'), '-f', a.format],
                         stdin=src, stdout=subprocess.PIPE, env=dict(os.environ, PYTHONIOENCODING='utf-8'))
if res.returncode:
    sys.exit(res.returncode)
if a.out:
    with open(a.out, 'wb') as f:
        f.write(res.stdout)
else:
    sys.stdout.buffer.write(res.stdout)
