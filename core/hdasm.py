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
_RET_LABEL = '__wiz_ret_sp'
_CACHE = {}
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
    """chạy hdcompiler cho một khối -> (địa chỉ nạp, bytes chain, offset chỗ vá SP)"""
    org, code = ORG, []
    for line in body:
        m = re.match(r'org\s+(\S+)', line)
        if m:
            org = int(m.group(1), 0)
        else:
            code.append(line)
    if org & 1:
        raise error('asm: org 0x%04X phải là địa chỉ chẵn' % org, ln)
    key = (org, tuple(code))
    if key in _CACHE:
        return _CACHE[key]
    tail = [_RET_LABEL + ':', 'er14 = 0x%04X' % MAGIC, 'sp = er14,pop er14']
    cut = next((k for k, l in enumerate(code) if l.split('#')[0].strip() == 'data:'), len(code))
    code[cut:cut] = tail
    if not any(l.startswith('home:') for l in code):
        code.insert(0, 'home:')
    res = subprocess.run([sys.executable, '-B', COMPILER, '-f', 'hex'],
                         input='\n'.join(['org 0x%04X' % org] + code), capture_output=True,
                         encoding='utf8', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    if res.returncode:
        err_lines = [x for x in res.stderr.strip().split('\n') if x.strip()]
        raise error('asm (hdcompiler): %s' % (err_lines[-1] if err_lines else 'failed'), ln)
    chain = bytes.fromhex(''.join(res.stdout.rstrip().split('\n')[-1].split()))     # dòng cuối là hex
    if len(chain) & 1:
        chain += b'\0'
    # Xác định chính xác offset của 0x5AA5 qua nhãn __wiz_ret_sp (+4 sau call pop er14),
    # không bị xung đột kể cả khi dữ liệu người dùng chứa 0x5AA5.
    m = re.search(r'\b%s\b[^\n]*?([0-9A-Fa-f]{4,5})' % _RET_LABEL, res.stderr)
    if m:
        patch_off = int(m.group(1), 16) - org + 4
        if not (0 <= patch_off <= len(chain) - 2 and chain[patch_off:patch_off + 2] == bytes([MAGIC & 255, MAGIC >> 8])):
            m = None
    if not m:
        if chain.count(bytes([MAGIC & 255, MAGIC >> 8])) != 1:
            raise error('asm: khối không được chứa giá trị 0x%04X' % MAGIC, ln)
        patch_off = chain.index(bytes([MAGIC & 255, MAGIC >> 8]))
    out = (org, chain, patch_off)
    _CACHE[key] = out
    return out


def routine(n, org, chain, patch_off=None):
    """lệnh máy gọn: giữ thanh ghi + PSW, vòng chép chain từ ROM seg 3 vào RAM, vá SP quay về, chuyển SP."""
    if patch_off is None:
        patch_off = chain.index(bytes([MAGIC & 255, MAGIC >> 8]))
    patch = org + patch_off
    words = len(chain) >> 1
    s = ['__rop%d:' % n,
         '    PUSH LR',
         '    PUSH XR4',
         '    PUSH QR8',
         '    MOV R12, PSW',
         '    PUSH R12',
         '    BL __rop%d_go' % n,
         '    POP R12',
         '    MOV PSW, R12',
         '    POP QR8',
         '    POP XR4',
         '    POP PC',
         '__rop%d_go:' % n,
         '    PUSH LR',
         '    PUSH ER14',
         '    MOV R2, #(__rop%d_d & 255)' % n,
         '    MOV R3, #((__rop%d_d >> 8) & 255)' % n,
         '    MOV R4, #%d' % (org & 255),
         '    MOV R5, #%d' % ((org >> 8) & 255),
         '    MOV R6, #%d' % (words & 255),
         '    MOV R7, #%d' % ((words >> 8) & 255),
         '__rop%d_cp:' % n,
         '    DSRI 3',
         '    L ER0, [ER2]',
         '    ST ER0, [ER4]',
         '    ADD ER2, #2',
         '    ADD ER4, #2',
         '    ADD ER6, #-1',
         '    BNE __rop%d_cp' % n,
         '    MOV ER0, SP',
         '    ST ER0, 0%04XH' % patch,
         '    MOV R14, #%d' % (org & 255),
         '    MOV R15, #%d' % ((org >> 8) & 255),
         '    MOV SP, ER14',
         '    POP PC',
         '__rop%d_d:' % n]
    for i in range(0, len(chain), 12):
        s.append('    DB ' + ', '.join(str(b) for b in chain[i:i + 12]))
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
