#!/usr/bin/env python3
"""menu_ext.py - mở rộng menu fx-580VN X quá 14 mục: bảng menu chuyển sang segment 3, mỗi mục mới có
icon / tên / phím tắt riêng. CHƯA kiểm chứng trên máy thật.

    python3 menu_ext.py rom.bin out.bin [--app app.wz --frame frame_580hexeditor.txt]
        --entry "name=cube,key=x,app"                  # mục chạy app Wiz (mode E0)
        --entry "name=Tinh,key=div,func=1,icon=a.png"  # mục chạy lại mode có sẵn của mục 1
    (mỗi --entry một mục mới, mục 13, 14, ...; tối đa 16 mục mới = 28 mục)

Thông số của --entry (ngăn cách bằng dấu phẩy):
    name=TEN        tên hiển thị (tối đa 30 byte; chữ Việt có dấu tốn 2 byte)
    name_vi=TEN     tên khi máy để tiếng Việt (bỏ trống = dùng name)
    icon=a.png      icon 48x23 (thr=N, invert, nokeep như patch_menu); không có icon -> dùng lại icon của mục gốc
    key=x|div|plus|minus|0xNN|<1 ký tự ASCII>   phím tắt (x = nút ×, div = ÷, plus = +, minus = −)
    app             chạy app Wiz (--app); phải có đúng 1 mục như vậy nếu dùng --app
    func=K          chạy mode của mục gốc K (1..12) thay vì app

Mục thêm trong SETUP (trang thông tin mod, không lưu lựa chọn nào):
    --setting-name "Casio Mod" --setting-name-vi "Thông tin mod"
    --setting-line "..."  --setting-line-vi "..."      (lặp, tối đa 4 dòng, mỗi dòng ~17 ký tự)

Cách làm (xem docs/menu-slots-icons.md): firmware đọc bảng menu (0:7FF8, 6 byte/mục: icon, mode, tên) ở 6 chỗ
(2:BA0C icon, 2:BAFC tên, 2:BAA6/2:BB10 nhãn phím, 2:C7D6/2:DBD0/2:DBEE mode). Mỗi chỗ là 1 lệnh 4 byte,
đổi thành BL sang đoạn mã ở 3:FD00 đọc bảng mới ở 3:F100. Icon / tên nằm ở segment 3 được chép vào RAM
(EA40 / EAD0) khi vẽ menu. Chuỗi so sánh phím (2:DA6E) rẽ sang 3:FD00 để nhận thêm phím tắt.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'core'))
import patch_menu as p
from u8asm import Assembler
import vncw

TBL, LBL, ICONS, NAMES, STUB = 0x3F100, 0x3F1B0, 0x3F200, 0x3EC00, 0x3FD00
SLOT = 64                               # 1 ô chữ: EN\0VI\0
STBL, SNAME, SLINE = 0x3E800, 0x3E840, 0x3E880      # bảng SETUP mới, tên mục, 4 dòng của trang
APP_LIMIT = STBL
SET_CNT, SET_TBL, SET_N, SET_ACT = 0x0A3E, 0x74C6, 14, 0x10     # số mục (chỉ số lớn nhất), bảng 4 byte/mục
ICON_BUF, NAME_BUF = 0xEA40, 0xEAD0
MAXEXTRA = 16
MAXAPPS = 16                            # mode E0..EF
NAME_MAX = 30                           # byte sau khi mã hoá (máy cắt ở 34)
NS = 12
S1LINE, S1_CODE = 0x3E980, 0xFC08          # chữ của trang SHIFT+1; mã phím mới
KEYS = {'x': 0xA8, 'div': 0xA9, 'plus': 0xA6, 'minus': 0xA7}
KEY_LABEL = {0xA8: 0x24, 0xA9: 0x26, 0xA6: 0x2B, 0xA7: 0x2D}  # mã phím (token) -> mã glyph trong font: x / + -
USED_KEYS = set(range(49, 58)) | {64} | set(range(66, 74))      # phím firmware đã dùng trong menu

# (địa chỉ ROM, byte gốc, tên stub)
SITES = [
    (0x2BA0C, '08a0f87f', 'S_icon'),     # L ER0, 7FF8[ER0]
    (0x2BA3E, '01f04698', 'S_iconcall'), # BL f_09826.l_020 (vẽ icon)
    (0x2BAFC, '08a2fc7f', 'S_name'),
    (0x2BB04, '01f0048f', 'S_namecall'),   # BL str_decompress_print.l_002     # L ER2, 7FFC[ER0]
    (0x2C7D6, '0890fa7f', 'S_modecur'),     # L R0, 7FFA[ER0]
    (0x2DBD0, '0890fa7f', 'S_mode'),
    (0x2DBEE, '0890fa7f', 'S_mode'),
    (0x2BAA6, '0892d27c', 'S_label'),    # L R2, 7CD2[ER0]
    (0x2BB10, '0892d27c', 'S_label'),
]
KEY_HOOK = (0x2DA6E, '01f0f69f')        # BL 0:9FF6 (nhánh "phím lạ" của menu)
LABEL_CMP = [(0x2BA8A, '127c', 'ff7c'), (0x2BB0A, '1279', '7f79')]   # chỉ vẽ nhãn cho idx < 18 -> nới ra


def text_slot(en, vi, limit, what):
    """EN\0VI\0 theo mã font máy (vi trống -> lặp lại en)."""
    out = b''
    for t in (en, en if vi is None else vi):
        try:
            b = vncw.encode(t)
        except ValueError as ex:
            sys.exit('error: %s %r: %s' % (what, t, ex))
        if len(b) > limit:
            sys.exit('error: %s %r dài %d byte, tối đa %d' % (what, t, len(b), limit))
        out += b + b'\0'
    assert len(out) <= SLOT
    return out


def parse_key(s):
    if s in KEYS:
        return KEYS[s]
    if s.lower().startswith('0x'):
        return int(s, 16)
    if len(s) == 1 and 32 <= ord(s) < 127:
        return ord(s)
    sys.exit('error: key=%r không hiểu (x|div|plus|minus|0xNN|1 ký tự)' % s)


def parse_entry(text):
    e = {'name': None, 'name_vi': None, 'icon': None, 'key': None, 'app': 0, 'func': None, 'thr': 128, 'invert': False, 'keep': True}
    for t in text.split(','):
        k, sep, v = t.strip().partition('=')
        if k == 'app':
            e['app'] = int(v) if sep else 1       # app thứ mấy (1 = --app đầu tiên)
        elif k == 'invert':
            e['invert'] = True
        elif k == 'nokeep':
            e['keep'] = False
        elif k in ('name', 'name_vi', 'icon'):
            e[k] = v
        elif k == 'key':
            e['key'] = parse_key(v)
        elif k in ('func', 'thr'):
            e[k] = int(v)
        else:
            sys.exit('error: --entry: không hiểu %r' % t)
    if e['name_vi'] is not None and e['name'] is None:
        sys.exit('error: có name_vi thì phải có name')
    if e['name'] is not None:
        e['slot'] = text_slot(e['name'], e['name_vi'], NAME_MAX, 'name')
    if bool(e['app']) == (e['func'] is not None):
        sys.exit('error: mỗi --entry cần ĐÚNG MỘT trong "app" hoặc "func=K"')
    if e['func'] is not None and not 1 <= e['func'] <= NS:
        sys.exit('error: func phải 1..%d' % NS)
    return e


def build_stubs(keys):
    """keys: [(mã phím 16-bit, idx)] -> mã asm."""
    s = []
    a = s.append
    a('ORG %05Xh' % STUB)
    # er0 = idx*6 -> er0 = con trỏ icon (>=D000 = icon ở segment 3: chép vào RAM ICON_BUF)
    a('S_icon:')            # chỉ nạp con trỏ icon (không chép vào RAM)
    a(' dsri 3'); a(' l er0, 0%04Xh[er0]' % (TBL & 0xFFFF))
    a(' rt')
    # thay cho BL f_09826.l_020 (vẽ bitmap): trên stack có đối số = con trỏ icon. Nếu icon ở segment 3
    # (ptr >= 0D000h) thì chép 138 byte lên STACK tạm, gọi hàm vẽ với con trỏ trỏ vào đó, rồi trả stack.
    a('S_iconcall:')
    a(' push er0'); a(' push er2'); a(' push er4'); a(' push er6')
    a(' mov er4, sp')
    a(' l er2, 8[er4]')
    a(' cmp r3, #0D0h'); a(' bge _ic_cp')
    a(' pop er6'); a(' pop er4'); a(' pop er2'); a(' pop er0')
    a(' b 09846h')
    a('_ic_cp:')
    a(' push lr'); a(' add sp, #-70'); a(' add sp, #-68')
    a(' mov er4, sp'); a(' mov r6, #138'); a(' mov r7, #0')
    a('_ic_l:')
    a(' dsri 3'); a(' l r0, [er2]'); a(' st r0, [er4]')
    a(' add er2, #1'); a(' add er4, #1'); a(' add er6, #-1'); a(' bne _ic_l')
    a(' mov er2, sp'); a(' push er2')
    a(' mov er4, sp')
    a(' l er0, 150[er4]'); a(' l er2, 148[er4]')   # PUSH LR = 4 byte (ELR+LR)
    a(' bl 09846h')
    a(' add sp, #2'); a(' add sp, #70'); a(' add sp, #68')
    a(' pop lr')
    a(' pop er6'); a(' pop er4'); a(' pop er2'); a(' pop er0')
    a(' rt')
    a('S_name:')            # chỉ nạp con trỏ tên (không chép vào RAM nữa)
    a(' dsri 3'); a(' l er2, 0%04Xh[er0]' % ((TBL + 4) & 0xFFFF))
    a(' rt')
    # thay cho BL str_decompress_print: tên ở segment 3 (ptr >= 0D000h) được chép vào STACK tạm rồi in,
    # nên không ghi vào RAM cố định nào (bản dùng EAD0 gây rác màn hình sau vài lần mở menu)
    a('S_namecall:')
    a(' cmp r3, #0D0h'); a(' bge _nc_cp')
    a(' b 08F04h')
    a('_nc_cp:')
    a(' push lr'); a(' push er4'); a(' push er6')
    a(' add sp, #-%d' % (NAME_MAX + 6))
    a(' mov er4, sp')
    a(' l r6, 0D12Bh'); a(' cmp r6, #1'); a(' bne _nc_l')       # máy để tiếng Việt: bỏ qua chuỗi EN
    a('_nc_sk:')
    a(' dsri 3'); a(' l r6, [er2]'); a(' add er2, #1'); a(' cmp r6, #0'); a(' bne _nc_sk')
    a('_nc_l:')
    a(' dsri 3'); a(' l r6, [er2]'); a(' st r6, [er4]')
    a(' add er2, #1'); a(' add er4, #1'); a(' cmp r6, #0'); a(' bne _nc_l')
    a(' mov er2, sp')
    a(' bl 08F04h')
    a(' add sp, #%d' % (NAME_MAX + 6))
    a(' pop er6'); a(' pop er4'); a(' pop pc')
    # er0 = idx*6 -> r0 = mode id
    a('S_mode:')
    a(' dsri 3'); a(' l r0, 0%04Xh[er0]' % ((TBL + 2) & 0xFFFF))
    a(' rt')
    # như S_mode nhưng cho vòng "tìm mục đang chạy để đặt con trỏ": mục mới (idx>=12) trừ app E0
    # trả 0FFh (không bao giờ khớp) -> con trỏ về mục gốc, không nhảy tới mục nhân đôi cuối bảng
    a('S_modecur:')
    a(' push er2'); a(' mov r2, r0')
    a(' dsri 3'); a(' l r0, 0%04Xh[er0]' % ((TBL + 2) & 0xFFFF))
    a(' cmp r2, #72'); a(' blt _mc_ret')
    a(' cmp r0, #0E0h'); a(' blt _mc_no')
    a(' cmp r0, #%d' % (0xE0 + MAXAPPS)); a(' blt _mc_ret')     # mode của app: E0..
    a('_mc_no:')
    a(' mov r0, #0FFh')
    a('_mc_ret:')
    a(' pop er2'); a(' rt')
    # er0 = idx -> r2 = ký tự nhãn phím (idx < 15: bảng gốc 0:7CD2, idx >= 15: bảng mới)
    a('S_label:')
    a(' dsri 3'); a(' l r2, 0%04Xh[er0]' % (LBL & 0xFFFF)); a(' rt')
    # nhánh "phím lạ" của menu: er12 = mã phím
    # SETUP: đọc bảng mục mới ở 3:%04X (byte 0 = mã hành động, byte 2..3 = con trỏ tên)
    a('S_setact:')
    a(' dsri 3'); a(' l r2, 0%04Xh[er2]' % (STBL & 0xFFFF))
    a(' rt')
    a('S_setstr:')
    a(' dsri 3'); a(' l er2, 0%04Xh[er0]' % ((STBL + 2) & 0xFFFF))
    a(' rt')
    a('S_setsel:')
    a(' cmp r4, #%d' % SET_ACT); a(' beq _set_page')
    a(' cmp r4, #13'); a(' bne _set_other')
    a(' b 2D5ECh')
    a('_set_other:')
    a(' b 2D5F6h')
    a('_set_page:')                                  # vẽ trang thông tin rồi chờ 1 phím
    a(' mov r0, #0'); a(' mov r1, #4'); a(' bl 08C0Ch')
    a(' mov r0, #14'); a(' st r0, 0D137h')
    a(' mov r0, #0'); a(' st r0, 0D139h')
    for i in range(4):
        ptr = (SLINE + SLOT * i) & 0xFFFF
        a(' mov r0, #0'); a(' mov r1, #%d' % (16 * i + 1))
        a(' mov r2, #%d' % (ptr & 255)); a(' mov r3, #%d' % (ptr >> 8))
        a(' bl S_namecall')
    a(' bl 09470h')
    a(' mov r0, #1'); a(' st r0, 0D139h')
    a(' mov r0, #1'); a(' bl 25C1Ah')
    a(' b 2D688h')
    a('S_key:')
    for i, (code, idx) in enumerate(keys):
        a(' cmp r12, #%d' % (code & 255)); a(' cmpc r13, #%d' % (code >> 8)); a(' beq _k%d' % i)
    a(' bl 09FF6h'); a(' b 2DA72h')
    for i, (code, idx) in enumerate(keys):
        a('_k%d:' % i); a(' mov r0, #%d' % idx); a(' b 2DBE4h')
    return '\n'.join(s) + '\n'


def install_apps(r, apps, frame_path, app_modes):
    """Dựng từng app Wiz thành một ảnh riêng (mode E0+k), đặt nối tiếp từ 3:0E40, nối hook theo chuỗi:
    hook 2:5E1E -> _TRAMP của ảnh 0 -> (không phải mode của nó) -> _TRAMP của ảnh 1 -> ... -> mã gốc.
    Tương tự hook 2:E234 qua _TRAMP3. Mỗi ảnh chứa cả runtime Wiz riêng; chỉ một app chạy mỗi lúc."""
    from asmapp import build_frame_app, build_game_app
    from u8asm import AsmError
    from wizc import WizError
    frame_text = open(frame_path, encoding='utf8').read()

    # runtime dùng chung cho mọi app .wz: đặt trước, heap bắt đầu sau biến của app tốn RAM nhất
    src_cache = {a: open(a, encoding='utf8', errors='strict' if a.lower().endswith('.wz') else 'replace').read() for a in apps}
    shared = None
    first = p.BASE
    wz = [a for a in apps if a.lower().endswith('.wz')]
    if wz:
        import re
        from asmapp import build_shared_runtime
        from targets import get_target, select_sections
        from wizc import compile_to_asm
        import wizimport
        from build import WizError as _WizErr
        tg = get_target('cwapp')
        lo, hi = 0, 0xE000
        try:
            for a in wz:
                # Chỉ cần compile_to_asm để đo __HEAP_LO/__HEAP_HI, không cần assemble cả ảnh thừa
                src = wizimport.expand_imports(select_sections(src_cache[a], tg), tg, a, _WizErr)
                body, _ = compile_to_asm(src, tg)
                lo = max(lo, int(re.search(r'__HEAP_LO EQU (0x\w+)', body).group(1), 16))
                hi = min(hi, int(re.search(r'__HEAP_HI EQU (0x\w+)', body).group(1), 16))
            rt, shared = build_shared_runtime(first, lo, hi)
        except (WizError, AsmError) as ex:
            sys.exit('error: %s' % ex)
        code = bytes(rt[first:]).rstrip(b'\xff')
        assert set(r[first:first + len(code)]) == {255}, 'vùng runtime không trống'
        r[first:first + len(code)] = code
        print('  runtime chung: %d byte ở %05X' % (len(code), first))
        first = (first + len(code) + 15) & ~15

    def one(path, base, mode, n1, n3):
        if path.lower().endswith('.wz'):
            return build_frame_app(src_cache[path], frame_text, path, base, mode, n1, n3, shared)
        return build_game_app(src_cache[path], frame_text, base, mode, n1, n3)

    n = len(apps)
    modes = [0xE0 + k for k in range(n)]
    bases = [first]
    syms = [None] * n
    imgs = [None] * n
    try:
        if n == 1:
            # Một app duy nhất: không có ảnh kế tiếp, dựng đúng MỘT lần!
            img, full, variables, sy = one(apps[0], bases[0], modes[0], None, None)
            imgs[0], syms[0] = img, sy
            print('  app 1: %s  mode %02X  ở %05X..%05X  (biến Wiz tới %s)' % (os.path.basename(apps[0]), modes[0], bases[0],
                  bases[0] + len(bytes(img[bases[0]:]).rstrip(b'\xff')), hex(max(variables.values())) if variables else '-'))
        else:
            for k in range(n):                      # lượt 1: đo kích thước (địa chỉ nối chưa cần đúng)
                res = one(apps[k], bases[k], modes[k], 0x25E22 if k < n - 1 else None, 0x2E238 if k < n - 1 else None)
                img = res[0]
                sz = max(i for i in range(len(img)) if img[i] != 0xFF) + 1 - bases[k]
                bases.append((bases[k] + sz + 15) & ~15)
                if k == n - 1:
                    imgs[k], syms[k], variables = img, res[3], res[2]
            nxt1, nxt3 = syms[n - 1]['_TRAMP'], syms[n - 1]['_TRAMP3']
            print('  app %d: %s  mode %02X  ở %05X..%05X  (biến Wiz tới %s)' % (n, os.path.basename(apps[n - 1]), modes[n - 1], bases[n - 1],
                  bases[n - 1] + len(bytes(imgs[n - 1][bases[n - 1]:]).rstrip(b'\xff')), hex(max(variables.values())) if variables else '-'))
            for k in range(n - 2, -1, -1):          # lượt 2: dựng ngược để biết địa chỉ ảnh kế tiếp
                img, full, variables, sy = one(apps[k], bases[k], modes[k], nxt1, nxt3)
                imgs[k], syms[k] = img, sy
                nxt1, nxt3 = sy['_TRAMP'], sy['_TRAMP3']
                print('  app %d: %s  mode %02X  ở %05X..%05X  (biến Wiz tới %s)' % (k + 1, os.path.basename(apps[k]), modes[k], bases[k],
                      bases[k] + len(bytes(img[bases[k]:]).rstrip(b'\xff')), hex(max(variables.values())) if variables else '-'))
    except (WizError, AsmError) as ex:
        sys.exit('error: %s' % ex)
    for k in range(n):
        code = bytes(imgs[k][bases[k]:]).rstrip(b'\xff')
        if bases[k] + len(code) > APP_LIMIT:
            sys.exit('error: app %d quá lớn: chồng lên vùng dữ liệu (3:%04X)' % (k + 1, APP_LIMIT & 0xFFFF))
        if set(r[bases[k]:bases[k] + len(code)]) != {255}:
            sys.exit('error: %05X.. không phải flash trống' % bases[k])
        r[bases[k]:bases[k] + len(code)] = code
    assert bytes(r[p.HOOK:p.HOOK + 4]) == p.HOOK_OLD, 'hook 25E1E khác ROM gốc'
    assert bytes(r[p.GRID:p.GRID + 4]) == p.GRID_OLD, 'hook 2E234 khác ROM gốc'
    t1, t3 = syms[0]['_TRAMP'], syms[0]['_TRAMP3']
    r[p.HOOK:p.HOOK + 4] = bytes([0x00, 0xF0 | (t1 >> 16), t1 & 255, (t1 >> 8) & 255])
    r[p.GRID:p.GRID + 4] = bytes([0x00, 0xF0 | (t3 >> 16), t3 & 255, (t3 >> 8) & 255])
    app_modes.extend(modes)


def shift1_stub():
    """bọc lời gọi lấy phím ở 2:F89E: gặp mã SHIFT+1 thì vẽ trang chữ, chờ 1 phím, trả mã "đóng menu"."""
    s = ['S_s1:', ' push lr', ' bl 25C1Ah',
         ' cmp r0, #%d' % (S1_CODE & 255), ' cmpc r1, #%d' % (S1_CODE >> 8), ' bne _s1_ret',
         ' push er4', ' push er8',
         ' l r0, 0D137h', ' l r1, 0D139h', ' push er0',
         ' mov r0, #0', ' mov r1, #4', ' bl 08C0Ch',
         ' mov r0, #14', ' st r0, 0D137h', ' mov r0, #0', ' st r0, 0D139h']
    for i in range(4):
        ptr = (S1LINE + SLOT * i) & 0xFFFF
        s += [' mov r0, #0', ' mov r1, #%d' % (16 * i + 1),
              ' mov r2, #%d' % (ptr & 255), ' mov r3, #%d' % (ptr >> 8), ' bl S_namecall']
    s += [' bl 09470h', ' mov r0, #1', ' bl 25C1Ah',
          ' pop er0', ' st r0, 0D137h', ' st r1, 0D139h',
          ' pop er8', ' pop er4',
          ' mov r0, #7', ' mov r1, #0FCh',          # như khi thoát menu OPTN
          '_s1_ret:', ' pop pc']
    return '\n'.join(s) + '\n'


def install_shift1(r, a, sym):
    en, vi = a.shift1_line, a.shift1_line_vi
    if len(en) > 4 or len(vi) > 4:
        sys.exit('error: trang SHIFT+1 tối đa 4 dòng')
    assert set(r[S1LINE:S1LINE + SLOT * 4]) == {255}, 'vùng chữ SHIFT+1 không trống'
    for i in range(4):
        b = text_slot(en[i] if i < len(en) else '', vi[i] if i < len(vi) else None, NAME_MAX, 'shift1-line')
        r[S1LINE + SLOT * i:S1LINE + SLOT * i + len(b)] = b
    for tab in (0x4390, 0x3BAC):                  # bảng phím SHIFT (thường, BASE-N): ô số 1
        assert r[tab:tab + 2] == b'\0\0', 'ô SHIFT+1 không trống'
        r[tab:tab + 2] = bytes([S1_CODE & 255, S1_CODE >> 8])
    assert r[0x2F89E:0x2F8A2].hex() == '01f21a5c', 'site 2F89E khác ROM gốc'
    t = sym['S_s1']
    r[0x2F89E:0x2F8A2] = bytes([0x01, 0xF0 | (t >> 16), t & 255, (t >> 8) & 255])
    print('  SHIFT+1: mở trang %d dòng chữ' % len(en))


def install_setting(r, a, sym):
    """Thêm mục thứ 15 vào SETUP: chọn nó mở một trang 4 dòng chữ, bấm phím bất kỳ để về."""
    en, vi = a.setting_line, a.setting_line_vi
    if len(en) > 4 or len(vi) > 4:
        sys.exit('error: trang SETUP tối đa 4 dòng')
    name = text_slot(a.setting_name, a.setting_name_vi, NAME_MAX, 'setting-name')
    for i in range(4):
        line = en[i] if i < len(en) else ''
        lv = vi[i] if i < len(vi) else None
        b = text_slot(line, lv, NAME_MAX, 'setting-line')
        r[SLINE + SLOT * i:SLINE + SLOT * i + len(b)] = b
    assert r[SET_CNT] == SET_N - 1, 'số mục SETUP khác ROM gốc'
    table = bytes(r[SET_TBL:SET_TBL + 4 * SET_N]) + bytes([SET_ACT, 0, SNAME & 255, (SNAME >> 8) & 255])
    r[STBL:STBL + len(table)] = table
    r[SNAME:SNAME + len(name)] = name
    r[SET_CNT] = SET_N

    def hook(addr, old, label, op):
        assert r[addr:addr + 4].hex() == old, 'site %05X khác ROM gốc' % addr
        t = sym[label]
        r[addr:addr + 4] = bytes([op, 0xF0 | (t >> 16), t & 255, (t >> 8) & 255])

    hook(0x0CD1E, '2892c674', 'S_setact', 1)      # L R2, 74C6[ER2]
    hook(0x2B91A, '08a2c874', 'S_setstr', 1)      # L ER2, 74C8[ER0]
    hook(0x2B92C, '01f0048f', 'S_namecall', 1)    # BL 0:8F04 (tên mục)
    hook(0x2D5E8, '0d7405c8', 'S_setsel', 0)      # CMP R4,#0DH / BC NE
    print('  SETUP: thêm mục %r' % a.setting_name)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom'); ap.add_argument('out')
    ap.add_argument('--app', action='append', default=[], help='app .wz (lặp được: app thứ 1, 2, ... = mode E0, E1, ...)'); ap.add_argument('--frame')
    ap.add_argument('--entry', action='append', default=[])
    ap.add_argument('--setting-name'); ap.add_argument('--setting-name-vi')
    ap.add_argument('--setting-line', action='append', default=[]); ap.add_argument('--setting-line-vi', action='append', default=[])
    ap.add_argument('--dispatch', action='store_true', default=True)
    ap.add_argument('--shift1-line', action='append', default=[]); ap.add_argument('--shift1-line-vi', action='append', default=[])
    a = ap.parse_args(argv)
    entries = [parse_entry(t) for t in a.entry]
    if not entries or len(entries) > MAXEXTRA:
        sys.exit('error: cần 1..%d --entry' % MAXEXTRA)
    used = sorted({e['app'] for e in entries if e['app']})
    if used and (min(used) < 1 or max(used) > len(a.app)):
        sys.exit('error: --entry app=N vượt quá số --app (%d)' % len(a.app))
    if a.app and not a.frame:
        sys.exit('error: --app cần --frame frame_580hexeditor.txt')
    if len(a.app) > MAXAPPS:
        sys.exit('error: tối đa %d app' % MAXAPPS)

    orig = open(a.rom, 'rb').read()
    r = bytearray(orig)
    app_modes = []
    if a.app:
        install_apps(r, a.app, a.frame, app_modes)
    if p.check_menu(orig):
        sys.exit('error: ROM gốc không phải fx-580VN X (bảng menu không khớp)')
    frame = p.menu_chrome(orig, p.MB)
    n = NS + len(entries)
    for lo, hi in ((TBL, TBL + 6 * 28), (LBL, LBL + 28), (ICONS, ICONS + 138 * MAXEXTRA),
                   (NAMES, NAMES + SLOT * MAXEXTRA), (STBL, SLINE + SLOT * 4), (STUB, STUB + 0x2C0)):
        if set(r[lo:hi]) != {255}:
            sys.exit('error: vùng %05X..%05X không trống' % (lo, hi))

    # bảng mới
    table = bytearray(orig[p.MB:p.MB + 6 * NS])
    labels = bytearray(orig[0x7CD2:0x7CD2 + 16] + b' ' * 12)
    keys = []
    for j, e in enumerate(entries):
        idx = NS + j
        base = (e['func'] - 1) if e['func'] is not None else 0
        _, icon_ptr, mode, data_ptr = p.mentry(orig, p.MB, base)
        if e['app']:
            mode = app_modes[e['app'] - 1]
        if e['icon']:
            bits = p.png_to_icon(e['icon'], e['thr'], e['invert'], e['keep'], frame)
            p.icon_putb(r, ICONS + 138 * j, bits)
            icon_ptr = (ICONS + 138 * j) & 0xFFFF
        if e['name'] is not None:
            nm = NAMES + SLOT * j
            r[nm:nm + len(e['slot'])] = e['slot']
            data_ptr = nm & 0xFFFF
        elif e['app']:
            sys.exit('error: mục "app" cần name=')
        table += bytes([icon_ptr & 255, icon_ptr >> 8, mode & 255, mode >> 8, data_ptr & 255, data_ptr >> 8])
        if e['key'] is not None:
            if e['key'] in USED_KEYS or e['key'] in [k for k, _ in keys]:
                sys.exit('error: phím 0x%02X đã dùng' % e['key'])
            keys.append((e['key'], idx))
            if True:
                labels[idx] = KEY_LABEL.get(e['key'], e['key'] if 32 <= e['key'] < 127 else 32)
        elif idx >= 16:
            labels[idx] = 32
    r[TBL:TBL + len(table)] = table
    r[LBL:LBL + len(labels)] = labels

    # stub + hook
    asm = Assembler('nX-U16/100')
    img = asm.assemble(build_stubs(keys) + (shift1_stub() if a.shift1_line else ''))
    sym = {k: asm.syms[k] for k in ('S_icon', 'S_iconcall', 'S_name', 'S_mode', 'S_modecur', 'S_namecall', 'S_label', 'S_key', 'S_setact', 'S_setstr', 'S_setsel')}
    for off, byt in img.items():
        r[off] = byt
    if a.shift1_line:
        sym['S_s1'] = asm.syms['S_s1']
        install_shift1(r, a, sym)
    for addr, old, st in SITES:
        assert r[addr:addr + 4].hex() == old, 'site %05X khác ROM gốc' % addr
        t = sym[st]
        r[addr:addr + 4] = bytes([0x01, 0xF0 | (t >> 16), t & 255, (t >> 8) & 255])      # BL seg:addr
    assert max(img) < STUB + 0x2C0
    if a.setting_name:
        install_setting(r, a, sym)
    addr, old = KEY_HOOK
    assert r[addr:addr + 4].hex() == old
    t = sym['S_key']
    r[addr:addr + 4] = bytes([0x00, 0xF0 | (t >> 16), t & 255, (t >> 8) & 255])            # B seg:addr
    for addr, old, new in LABEL_CMP:
        assert r[addr:addr + 2].hex() == old
        r[addr:addr + 2] = bytes.fromhex(new)
    assert r[p.CNT] == NS - 1 or r[p.CNT] == NS
    r[p.CNT] = n - 1
    open(a.out, 'wb').write(r)
    print('OK %s: %d mục (12 gốc + %d mới), bảng menu ở 3:%04X, stub ở 3:%04X' % (a.out, n, len(entries), TBL & 0xFFFF, STUB & 0xFFFF))
    for j, e in enumerate(entries):
        k = [c for c, i in keys if i == NS + j]
        print('  mục %d: %-12s %s  phím %s' % (NS + j + 1, e['name'] or '(tên gốc)', ('app=%d' % e['app']) if e['app'] else 'func=%d' % e['func'],
                                              ('0x%02X' % k[0]) if k else '-'))


if __name__ == '__main__':
    main()
