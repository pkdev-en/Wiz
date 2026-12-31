"""fwlabels.py - biến file `labels` (nhãn hàm/dữ liệu firmware fx-580VN X) thành các dòng EQU cho u8asm.

Mỗi nhãn thành  fw_<tên> EQU <địa chỉ>  (dấu '.' trong tên đổi thành '_'); nhãn cục bộ (.l_xxx) bị bỏ.
Dùng trong asm:  bl fw_line_draw   /   l r0, fw_d_modifiers ...
"""
import os, re

HERE = os.path.dirname(os.path.abspath(__file__))


def parse(text):
    out, seen = [], set()
    for line in text.replace('\r', '').split('\n'):
        line = line.split('#', 1)[0] if line.lstrip().startswith('#') else line
        m = re.match(r'^\s*(?:d_)?([0-9A-Fa-f]{3,5})\s+([A-Za-z_][\w.]*)', line)
        if not m:
            continue
        addr, name = m.group(1), m.group(2).replace('.', '_')
        if name in seen:
            continue
        seen.add(name)
        out.append((name, int(addr, 16)))
    return out


def equ_text(path=None):
    path = path or os.path.join(HERE, 'firmware_labels.txt')
    items = parse(open(path, encoding='utf8', errors='replace').read())
    return '\n'.join('fw_%s EQU 0%05XH' % (n, a) for n, a in items) + '\n'


if __name__ == '__main__':
    print(equ_text())
