#!/usr/bin/env python3
"""rop.py - chạy hdcompiler (trình biên dịch ROP chain, trong rop/) từ thư mục Wiz.

    python3 core/rop.py prog.asm [-m 580vnx|880btg] [-f key|hex] [-o out.txt]
    python3 core/rop.py -m 580vnx -g 0x09fa8 -p 4   # tìm gadget tương đương (cần rom.bin + disas.txt)
"""
import argparse, os, subprocess, sys

ROP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'rop')

ap = argparse.ArgumentParser(description='ROP chain compiler (hdcompiler)')
ap.add_argument('prog', nargs='?', help='file .asm, hoặc tên mẫu trong rop/<model>_ropchain/')
ap.add_argument('-m', '--model', default='580vnx', choices=('580vnx', '880btg'))
ap.add_argument('-f', '--format', default='hex', choices=('hex', 'key'))
ap.add_argument('-o', '--out')
ap.add_argument('-g', '--gadget-adr')
ap.add_argument('-gb', '--gadget-bin')
ap.add_argument('-gn', '--gadget-nword')
ap.add_argument('-p', '--preview-count')
a = ap.parse_args()

compiler = os.path.join(ROP, a.model, 'compiler_.py')
env = dict(os.environ, PYTHONIOENCODING='utf-8')
cmd = [sys.executable, '-B', compiler, '-f', a.format]

if a.gadget_adr or a.gadget_bin or a.gadget_nword:
    if a.gadget_adr:
        cmd += ['-g', a.gadget_adr]
    if a.gadget_bin:
        cmd += ['-gb', a.gadget_bin]
    if a.gadget_nword:
        cmd += ['-gn', a.gadget_nword]
    if a.preview_count:
        cmd += ['-p', a.preview_count]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, env=env)
else:
    if not a.prog:
        ap.error('cần file .asm (hoặc dùng -g/-gb/-gn)')
    path = a.prog
    if not os.path.isfile(path):
        path = os.path.join(ROP, a.model + '_ropchain', a.prog + '.asm')
    if not os.path.isfile(path):
        sys.exit('error: không thấy %s' % a.prog)
    with open(path, 'rb') as src:
        res = subprocess.run(cmd, stdin=src, stdout=subprocess.PIPE, env=env)

if res.returncode:
    sys.exit(res.returncode)
if a.out:
    with open(a.out, 'wb') as f:
        f.write(res.stdout)
else:
    sys.stdout.buffer.write(res.stdout)
