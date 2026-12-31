"""asmapp.py - build a hand-written assembly app (e.g. the fx-580VN X hex editor) for the 'cwapp' target.

The app source may use the Lexide/Casio spelling (type()/model/romwindow, `cseg #3 at 1000h`,
`S:OFFSETH` addresses, `#BYTE1/2/3 sym`, bp/fp, tabs, ...); convert() rewrites that into what u8asm.py
understands.  The result is glued behind template_cwapp.asm (trampolines + _APP), whose `_run`
jumps to the app's entry label (the first label of the app source unless told otherwise).
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))


def convert(text):
    out = []
    for line in text.replace('\r', '').split('\n'):
        if re.match(r'^\s*(type\s*\(|model\b|romwindow\b)', line, re.I):
            continue
        if re.match(r'^\s*cseg\b', line, re.I):          # placement is decided by the cwapp template
            continue
        line = re.sub(r'(?i)(?<=EQU )\s*(\d):([0-9A-F]+)H\b', lambda m: ' (%s<<16)+0%sH' % (m.group(1), m.group(2)), line)
        line = re.sub(r'#BYTE1\s+(\w+)', r'#(\1 & 255)', line)
        line = re.sub(r'#BYTE2\s+(\w+)', r'#((\1 >> 8) & 255)', line)
        line = re.sub(r'#BYTE3\s+(\w+)', r'#((\1 >> 16) & 255)', line)
        code, sc, cm = line.partition(';')
        code = re.sub(r'(?i)\bbp\b', 'er12', code)
        code = re.sub(r'(?i)\bfp\b', 'er14', code)
        out.append(code + sc + cm)
    return '\n'.join(out).replace('\t', ' ') + '\n'


def make_asm_app(app_text, entry=None):
    """-> full assembly text (template + app + strings), entry label"""
    body = convert(app_text)
    if entry is None:
        m = re.search(r'^([A-Za-z_.][A-Za-z0-9_.$]*):', body, re.M)
        if not m:
            raise ValueError('no label found in the app source (cannot guess the entry point)')
        entry = m.group(1)
    t = open(os.path.join(HERE, 'template_cwapp.asm'), encoding='utf8', errors='replace').read()
    t = t.replace('\r', '').replace('\t', ' ')
    keep = []
    for line in t.split('\n'):
        if re.match(r'^\s*(type\s*\(|model\b|romwindow\b|extrn\b|public\b)', line, re.I):
            continue
        if re.match(r'^__exit:', line):          # Wiz exit() needs the Wiz runtime (__key); not used by an asm app
            break
        if re.match(r'^\s*b\s+_main\s*$', line, re.I):
            line = '    B %s' % entry
        keep.append(line)
    return '\n'.join(keep) + '\n' + body + '\n', entry


def build_asm_app(app_text, entry=None):
    from u8asm import Assembler, to_bin
    from targets import get_target
    tg = get_target('cwapp')
    full, entry = make_asm_app(app_text, entry)
    asm = Assembler(tg.core)
    img = asm.assemble(full)
    return to_bin(img), full, {}, asm.syms


# ---------------------------------------------------------------------------
# Wiz program inside a hand-written mode frame (frame_580hexeditor.txt):
#   1. wizc compiles the .wz to asm (f_main, __init, data ...)
#   2. the frame's "hello" drawing in _repaint is replaced by `bl f_main`  (main() = ONE frame, must return)
#   3. __rt_init + __init run once in _$start
#   4. trampolines + frame + Wiz asm + runtime are assembled again and patched into the ROM
# exit() is not available in this mode (MENU / SHIFT+MENU / SHIFT+AC come from the frame).
# ---------------------------------------------------------------------------

def tramp_template(t, base=0x30E40, mode=0xE0, nxt1=None, nxt3=None):
    """Tham số hoá phần trampoline của template cho NHIỀU app trong một ROM:
    base = địa chỉ ROM của ảnh (ORG), mode = mode id ảnh này trả lời,
    nxt1/nxt3 = địa chỉ ROM (20 bit) của _TRAMP / _TRAMP3 của ảnh KẾ TIẾP (chuỗi trách nhiệm);
    None = ảnh cuối: chạy lại đúng lệnh gốc bị hook đè."""
    t = t.replace('ORG 30E40h', 'ORG 0%05Xh' % base, 1)
    t = t.replace('0E0h', '0%02Xh' % mode)
    if nxt1 is not None:
        old = '_t_old:\n    cmp r8, #03h\n    bne _t_back\n    b 25E88h\n_t_back:\n    b 25E22h'
        assert old in t, 'template_cwapp.asm: khối _t_old đã đổi'
        t = t.replace(old, '_t_old:\n    b 0%05Xh' % nxt1, 1)
    if nxt3 is not None:
        old = '_t3_back:\n    push lr\n    push xr4\n    b 2E238h'
        assert old in t, 'template_cwapp.asm: khối _t3_back đã đổi'
        t = t.replace(old, '_t3_back:\n    b 0%05Xh' % nxt3, 1)
    return t

def build_shared_runtime(base, heap_lo, heap_hi):
    """runtime.asm hợp dịch MỘT lần tại `base`, mọi app .wz gọi chung. -> (ảnh bin, symbols)"""
    from u8asm import Assembler, to_bin
    from targets import get_target
    from build import runtime_for
    tg = get_target('cwapp')
    head = 'ORG 0%05Xh\n_ROMSEG EQU %d\n__HEAP_LO EQU 0x%04X\n__HEAP_HI EQU 0x%04X\n' % (
        base, base >> 16, heap_lo, heap_hi)
    asm = Assembler(tg.core)
    img = asm.assemble(head + runtime_for(tg))
    return to_bin(img), dict(asm.syms)


def build_frame_app(wz_text, frame_text, path=None, base=0x30E40, mode=0xE0, nxt1=None, nxt3=None, shared=None):
    from u8asm import Assembler, to_bin
    from targets import get_target, select_sections
    from wizc import compile_to_asm
    import wizimport
    from build import runtime_for, WizError
    tg = get_target('cwapp')
    src = select_sections(wz_text, tg)
    src = wizimport.expand_imports(src, tg, path, WizError)
    body, variables = compile_to_asm(src, tg)

    frame = frame_text.replace('\r', '')
    frame = re.sub(r'(_\$start:\s*\n)(\s*)bl\s+_hex_editor\b',
                   lambda m: m.group(1) + '\tbl\t__rt_init\n\tbl\t__init\n\tbl\t_hex_editor', frame, count=1)
    a = frame.index('\n_repaint:')
    b = frame.index('\n_restore_SFR:')
    frame = frame[:a] + (
        '\n_repaint:\n'
        '\tpush\tlr\n'
        '\tbl\t_enter\n'
        '\tl\tr0,\t10h[fp]\n'
        '\tpush\ter14\n'
        '\tbeq\t_$rp_draw\n'
        '\tmov\tr0,\t#0\n'
        '\tst\tr0,\t0E800h\n'
        '\tst\tr0,\t0E801h\n'
        '\tst\tr0,\t0E803h\n'
        '\tmov\tr0,\t#0C0h\n'
        '\tst\tr0,\t0E802h\n'
        '\tmov\tr0,\t#040h\n'
        '\tst\tr0,\t0E804h\n'
        '\tbl\t__clear\n'
        '_$rp_draw:\n'
        '\tbl\tf_main\n'
        '\tpop\ter14\n'
        '\tbl\t_render_stat_bar\n'
        '\tb\t_leave\n'
    ) + frame[b:]

    t = open(os.path.join(HERE, 'template_cwapp.asm'), encoding='utf8', errors='replace').read()
    t = t.replace('\r', '').replace('\t', ' ')
    t = t[:t.index('\n_run:')]
    t = tramp_template(t, base, mode, nxt1, nxt3)
    t = re.sub(r'    bl _run .*?\n(?:\s+;.*\n)*', '    bl _hex_editor_mode ; khung mode: vòng phím + menu; Wiz main() chạy mỗi vòng\n', t, count=1)
    keep = [l for l in t.split('\n') if not re.match(r'^\s*(type\s*\(|model\b|romwindow\b|extrn\b|public\b)', l, re.I)]
    if shared is None:
        full = '\n'.join(keep) + '\n' + convert(frame) + '\n' + body + '\n' + runtime_for(tg)
    else:                       # runtime nằm sẵn trong ROM: chỉ khai báo địa chỉ các nhãn của nó
        body = re.sub(r'(?m)^__HEAP_(LO|HI) EQU .*$', '', body)
        mine = '\n'.join(keep) + '\n' + convert(frame) + '\n' + body
        own = set(re.findall(r'(?m)^\s*([A-Za-z_]\w*)(?::|\s+EQU\b)', mine))
        equ = ''.join('%s EQU 0%05Xh\n' % (k, v) for k, v in shared.items() if k not in own)
        i = mine.index('ORG ')
        full = mine[:i] + equ + mine[i:]
    asm = Assembler(tg.core)
    img = asm.assemble(full)
    return to_bin(img), full, variables, asm.syms


# ---------------------------------------------------------------------------
# Game viết bằng asm, gọi thẳng hàm có sẵn của máy (nhãn trong firmware_labels.txt -> fw_<tên>)
# bọc trong khung mode (frame_580hexeditor.txt): mỗi vòng khung gọi `game_frame` (thay chỗ vẽ "hello" trong _repaint).
# game_frame phải return sau MỘT khung hình; khung lo SHIFT/ALPHA, MENU, SHIFT+AC.
# ---------------------------------------------------------------------------
def build_game_app(game_text, frame_text, base=0x30E40, mode=0xE0, nxt1=None, nxt3=None):
    from u8asm import Assembler, to_bin
    from targets import get_target
    import fwlabels
    tg = get_target('cwapp')
    frame = frame_text.replace('\r', '')
    a = frame.index('\n_repaint:')
    b = frame.index('\n_restore_SFR:')
    frame = frame[:a] + '\n_repaint:\n\tpush\tlr\n\tbl\t_enter\n\tpush\ter14\n\tbl\tgame_frame\n\tpop\ter14\n\tbl\t_render_stat_bar\n\tb\t_leave\n' + frame[b:]
    t = open(os.path.join(HERE, 'template_cwapp.asm'), encoding='utf8', errors='replace').read()
    t = t.replace('\r', '').replace('\t', ' ')
    t = t[:t.index('\n_run:')]
    t = tramp_template(t, base, mode, nxt1, nxt3)
    t = re.sub(r'    bl _run .*?\n(?:\s+;.*\n)*', '    bl _hex_editor_mode ; khung mode; game_frame chạy mỗi vòng\n', t, count=1)
    keep = [l for l in t.split('\n') if not re.match(r'^\s*(type\s*\(|model\b|romwindow\b|extrn\b|public\b)', l, re.I)]
    full = '\n'.join(keep) + '\n' + fwlabels.equ_text() + convert(frame) + '\n' + convert(game_text)
    asm = Assembler(tg.core)
    img = asm.assemble(full)
    return to_bin(img), full, {}, asm.syms
