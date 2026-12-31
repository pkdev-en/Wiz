"""hdasm.py - khối `asm:` trong .wz viết đúng cú pháp hdcompiler (rop/Guide.md), và pressed().

Mỗi khối được chính rop/580vnx/compiler_.py dịch thành ROP chain. Lệnh máy nhỏ đi kèm chép chain
vào RAM (mặc định 0xD400, đổi bằng `org`), nhảy vào chạy rồi quay về code Wiz. Chỉ cho ROM 580VN X.
Dữ liệu (str, hex...) đặt SAU một dòng nhãn `data:` để chain không chạy vào đó.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.join(HERE, '..', 'rop', '580vnx', 'compiler_.py')
ORG = 0xD400
MAGIC = 0x5AA5                              # chỗ giữ SP để quay về
BLOCK = re.compile(r'^([ \t]*)asm[ \t]*:[ \t]*(?:#.*)?$')


def expand(src, error):
    """thay mỗi khối asm: bằng `asm "@rop N"` (giữ số dòng). -> (src mới, [(dòng, các dòng khối)])"""
    out, blocks, lines, i = [], [], src.split('\n'), 0
    while i < len(lines):
        m = BLOCK.match(lines[i].rstrip('\r'))
        if not m:
            out.append(lines[i])
            i += 1
            continue
        ind, start, body = m.group(1), i + 1, []
        i += 1
        while i < len(lines):
            line = lines[i].rstrip()
            code = line.split('#')[0].strip()
            if code and not (line.startswith(ind) and line[len(ind):len(ind) + 1] in (' ', '\t')):
                break
            body.append(line.strip())
            i += 1
        if not any(l and not l.startswith('#') for l in body):
            raise error('khối asm: rỗng', start)
        out.append('%sasm "@rop %d"' % (ind, len(blocks)))
        out += [''] * len(body)
        blocks.append((start, body))
    return '\n'.join(out), blocks


def compile_chain(body, ln, error):
    """chạy hdcompiler cho một khối -> (địa chỉ nạp, bytes chain)"""
    org, code = ORG, []
    for line in body:
        m = re.match(r'org\s+(\S+)', line)
        if m:
            org = int(m.group(1), 0)
        else:
            code.append(line)
    tail = ['er14 = 0x%04X' % MAGIC, 'sp = er14,pop er14']
    cut = next((k for k, l in enumerate(code) if l.split('#')[0].strip() == 'data:'), len(code))
    code[cut:cut] = tail
    if not any(l.startswith('home:') for l in code):
        code.insert(0, 'home:')
    res = subprocess.run([sys.executable, '-B', COMPILER, '-f', 'hex'],
                         input='\n'.join(['org 0x%04X' % org] + code), capture_output=True,
                         encoding='utf8', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    if res.returncode:
        raise error('asm (hdcompiler): %s' % res.stderr.strip().split('\n')[-1], ln)
    chain = bytes.fromhex(''.join(res.stdout.rstrip().split('\n')[-1].split()))     # dòng cuối là hex
    if len(chain) & 1:
        chain += b'\0'
    if chain.count(bytes([MAGIC & 255, MAGIC >> 8])) != 1:
        raise error('asm: khối không được chứa giá trị 0x%04X' % MAGIC, ln)
    return org, chain


def routine(n, org, chain):
    """lệnh máy: giữ thanh ghi, chép chain vào RAM, ghi SP quay về, chuyển SP sang chain."""
    patch = org + chain.index(bytes([MAGIC & 255, MAGIC >> 8]))
    s = ['__rop%d:' % n, '    PUSH LR', '    PUSH XR4', '    PUSH QR8', '    BL __rop%d_go' % n,
         '    POP QR8', '    POP XR4', '    POP PC',
         '__rop%d_go:' % n, '    PUSH LR', '    PUSH ER14']
    for k in range(0, len(chain), 2):
        s += ['    MOV R0, #%d' % chain[k], '    MOV R1, #%d' % chain[k + 1], '    ST ER0, 0%04XH' % (org + k)]
    s += ['    MOV ER0, SP', '    ST ER0, 0%04XH' % patch,
          '    MOV R14, #%d' % (org & 255), '    MOV R15, #%d' % (org >> 8),
          '    MOV SP, ER14', '    POP PC']
    return s


# chuỗi và chú thích được khớp trước để không thay chữ nằm trong đó
PRESSED = re.compile(r'''("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|#.*)|(?<![\w.])pressed\s*\(\s*([^()]*?)\s*\)''')


def sugar(src, error):
    """`pressed(K)` -> hàm Wiz thêm ở CUỐI file (giữ nguyên số dòng)."""
    own_pressed = re.search(r'(?m)^def\s+pressed\b', src)
    out, extra, count = [], [], 0
    for ln, line in enumerate(src.split('\n'), 1):
        line = line.rstrip('\r')
        def repl(m):
            nonlocal count
            if m.group(1) or own_pressed:
                return m.group(0)
            key = m.group(2)
            if not re.match(r'^(K_\w+|\d+)$', key):
                raise error('pressed() chỉ nhận tên phím K_... hoặc số', ln)
            n = count
            count += 1
            extra.extend(['__p%d = 1' % n,            # 1: phím đang giữ sẵn lúc vào app không tính
                          'def __pressed%d():' % n,
                          '    global __p%d' % n,
                          '    d = 0',
                          '    if key_down(%s):' % key,
                          '        d = 1',
                          '    r = 0',
                          '    if d == 1 and __p%d == 0:' % n,
                          '        r = 1',
                          '    __p%d = d' % n,
                          '    return r'])
            return '__pressed%d()' % n

        out.append(PRESSED.sub(repl, line))
    return '\n'.join(out + extra) + '\n'
