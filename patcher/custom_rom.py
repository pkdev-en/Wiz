#!/usr/bin/env python3
"""custom_rom.py - dựng ROM fx-580VN X đã custom từ MỘT file cấu hình .ini

    python3 custom_rom.py examples/mod_test.ini [-o mod.bin]

    [rom]           input=, output=, frame=         (đường dẫn tính từ thư mục của file .ini)
    [app TÊN]       src=app.wz|app.asm, key=, icon= (tối đa 16; TÊN hiện trên menu)
    [func TÊN]      func=1..12, key=, icon=         (nhân đôi một chức năng gốc)
    [setting]       name=, line1= .. line4=         (mục thêm trong SETUP)
    [shift1]        line1= .. line4=                (trang chữ mở bằng SHIFT+1)

GUI sau này chỉ cần gọi build(config_path) hoặc make_args(...).
"""
import argparse
import configparser
import os
import sys

import menu_ext      # menu, SETUP, SHIFT+1, cài app + runtime chung

HERE = os.path.dirname(os.path.abspath(__file__))


def make_args(path, output=None):
    """đọc .ini -> (danh sách tham số cho menu_ext.main, đường dẫn ROM ra)"""
    cfg = configparser.ConfigParser(interpolation=None)
    with open(path, encoding='utf8') as f:
        cfg.read_file(f)
    base = os.path.dirname(os.path.abspath(path))

    def full(p):
        return os.path.normpath(os.path.join(base, p))

    if not cfg.has_section('rom') or 'input' not in cfg['rom']:
        raise ValueError('thiếu [rom] input=')
    rom = cfg['rom']
    out = os.path.abspath(output) if output else full(rom.get('output', 'mod.bin'))
    args = [full(rom['input']), out]
    apps, entries = [], []
    for sec in cfg.sections():
        kind, _, name = sec.partition(' ')
        if kind not in ('rom', 'app', 'func', 'setting', 'shift1'):
            raise ValueError('mục lạ [%s]' % sec)
        if kind not in ('app', 'func'):
            continue
        s, name = cfg[sec], name.strip()
        if not name or ',' in name:
            raise ValueError('[%s]: tên phải có và không chứa dấu phẩy' % sec)
        parts = ['name=' + name]
        if kind == 'app':
            apps.append(full(s['src']))
            parts.append('app=%d' % len(apps))
        else:
            parts.append('func=' + s['func'])
        if 'key' in s:
            parts.append('key=' + s['key'])
        if 'icon' in s:
            parts.append('icon=' + full(s['icon']))
        entries.append(','.join(parts))
    for a in apps:
        args += ['--app', a]
    if apps:
        args += ['--frame', full(rom.get('frame', os.path.join(HERE, 'frame_580hexeditor.txt')))]
    for e in entries:
        args += ['--entry', e]
    for sec, opt in (('setting', '--setting-line'), ('shift1', '--shift1-line')):
        if cfg.has_section(sec):
            for i in range(1, 5):
                if 'line%d' % i in cfg[sec]:
                    args += [opt, cfg[sec]['line%d' % i]]
    if cfg.has_section('setting'):
        args += ['--setting-name', cfg['setting']['name']]
    return args, out


def build(path, output=None):
    args, out = make_args(path, output)
    menu_ext.main(args)
    return out


def main():
    ap = argparse.ArgumentParser(description='Custom ROM fx-580VN X từ file .ini')
    ap.add_argument('config')
    ap.add_argument('-o', '--out')
    a = ap.parse_args()
    try:
        build(a.config, a.out)
    except (OSError, ValueError, KeyError, configparser.Error) as ex:
        sys.exit('error: %s' % ex)


if __name__ == '__main__':
    main()
