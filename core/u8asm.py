# tham khao tu nguon file pdf nX-U16/100 Core Instruction Manual va nX-U8/100 Core Instruction Manual
import re
import sys

COND = {
    'GE': 0x0, 'LT': 0x1, 'GT': 0x2, 'LE': 0x3,
    'GES': 0x4, 'LTS': 0x5, 'GTS': 0x6, 'LES': 0x7,
    'NE': 0x8, 'EQ': 0x9, 'NV': 0xA, 'OV': 0xB,
    'PS': 0xC, 'NS': 0xD, 'AL': 0xE,
}

ALU_RR = {'ADD': 0x1, 'ADDC': 0x6, 'AND': 0x2, 'CMP': 0x7, 'CMPC': 0x5,
          'MOV': 0x0, 'OR': 0x3, 'XOR': 0x4, 'SUB': 0x8, 'SUBC': 0x9}
ALU_IMM = {'ADD': 0x1, 'ADDC': 0x6, 'AND': 0x2, 'CMP': 0x7, 'CMPC': 0x5,
           'MOV': 0x0, 'OR': 0x3, 'XOR': 0x4}
SHIFT = {'SLL': 0xA, 'SLLC': 0xB, 'SRL': 0xC, 'SRLC': 0xD, 'SRA': 0xE}


# Per-core facts. 'table' is the opcode table the encoder uses: both manuals' Chapter 4 are
# identical (verified by tools/check_core_tables.py), so both point at the same table.
ENCODING_TABLE = 'u8_u16_common'
CORES = {
    'nX-U8/100': {'family': 'U8', 'table': ENCODING_TABLE, 'bcond_cycles': (1, 3)},
    # U16 manual 1.1: A33/A34 core -> Bcond 1 (not taken) / 3 (taken); A35 core -> 1 / 2.
    # A34 is the default the manual names when a chip's datasheet does not say. ML620906 TRG: COREREV=A3.2.
    'nX-U16/100': {'family': 'U16', 'table': ENCODING_TABLE, 'bcond_cycles': (1, 3)},
}
_CORE_ALIASES = {'u8': 'nX-U8/100', 'nxu8': 'nX-U8/100', 'nx-u8/100': 'nX-U8/100', 'nx-u8': 'nX-U8/100',
                 'u16': 'nX-U16/100', 'nxu16': 'nX-U16/100', 'nx-u16/100': 'nX-U16/100', 'nx-u16': 'nX-U16/100'}


def resolve_core(name):
    key = _CORE_ALIASES.get(str(name).strip().lower())
    if key is None:
        raise ValueError('unknown core %r (use %s)' % (name, ', '.join(CORES)))
    return key


class AsmError(Exception):
    pass


_RE_REG = re.compile(r'(?i)r(\d+)')
_RE_EREG = re.compile(r'(?i)er(\d+)')
_RE_HEX_H = re.compile(r'(?i)\b([0-9][0-9a-f]*)h\b')
_RE_HEX_0X = re.compile(r'(?i)0x([0-9a-f]+)')
_RE_IDENT = re.compile(r'[A-Za-z_.$][A-Za-z0-9_.$]*')
_RE_DSR = re.compile(r'(?i)^r(\d+):(.+)$')
_RE_GB = re.compile(r'GB(GES|LTS|GTS|LES|GE|LT|GT|LE|NE|EQ|NV|OV|PS|NS)')
_RE_BC = re.compile(r'B(GES|LTS|GTS|LES|GE|LT|GT|LE|NE|EQ|NV|OV|PS|NS|AL)')
_RE_JC = re.compile(r'J(GES|LTS|GTS|LES|GE|LT|GT|LE|NE|EQ|NV|OV|PS|NS)')
_RE_XR = re.compile(r'^(XR|QR)(\d+)$')
_RE_LEA_R = re.compile(r'\[(?i:er)(\d+)\]')
_RE_LEA_DR = re.compile(r'(.+)\[(?i:er)(\d+)\]')
_RE_BIT_R = re.compile(r'(?i)r(\d+)\.([0-7])')
_RE_BIT_M = re.compile(r'(.+)\.([0-7])')
_RE_LABEL = re.compile(r'^([A-Za-z_.$][A-Za-z0-9_.$]*):\s*(.*)$')
_RE_EQU = re.compile(r'^([A-Za-z_.$][A-Za-z0-9_.$]*)\s+EQU\s+(.+)$', re.I)
_RE_SPLIT_OP = re.compile(r',(?![^\[]*\])')
_RE_INT = re.compile(r'^[+-]?\d+$')


_REGS = {}
for _i in range(16):
    _REGS[f'r{_i}'] = _REGS[f'R{_i}'] = _i
_EREGS = {}
for _i in range(0, 16, 2):
    _EREGS[f'er{_i}'] = _EREGS[f'ER{_i}'] = _i
_BC_MAP = {'B' + _k: _v for _k, _v in COND.items()}
_JC_MAP = {'J' + _k: _v for _k, _v in COND.items() if _k != 'AL'}
_GB_MAP = {'GB' + _k: 'J' + _k for _k in COND if _k != 'AL'}
_SIMPLE_INSNS = {'NOP': 0xFE8F, 'RT': 0xFE1F, 'RTI': 0xFE0F, 'BRK': 0xFFFF,
                 'EI': 0xED08, 'DI': 0xEBF7, 'SC': 0xED80, 'RC': 0xEB7F,
                 'CPLC': 0xFECF, 'INC': 0xFE2F, 'DEC': 0xFE3F}


def _reg(tok):
    v = _REGS.get(tok)
    return v if v is not None else _REGS.get(tok.upper())


def _ereg(tok):
    v = _EREGS.get(tok)
    return v if v is not None else _EREGS.get(tok.upper())


class Assembler:
    def __init__(self, core='nX-U8/100', relax=True):
        self.syms = {}
        self.core = resolve_core(core)
        self.core_info = CORES[self.core]
        self.relax = relax
        self._short_sites = set()

    # ---- expression evaluation -------------------------------------
    def ev(self, s, final):
        s = s.strip()
        if s in self.syms:
            return self.syms[s]
        if s and s[0] in '0123456789+-':
            if s.isascii() and s.isdigit():
                return int(s)
            if _RE_INT.match(s):
                return int(s)
            if len(s) > 2 and s[0] == '0' and s[1] in 'xX':
                try:
                    return int(s, 16)
                except ValueError:
                    pass
        s = _RE_HEX_H.sub(lambda m: str(int(m.group(1), 16)), s)
        s = _RE_HEX_0X.sub(lambda m: str(int(m.group(1), 16)), s)

        def sub(m):
            n = m.group(0)
            if n in self.syms:
                return str(self.syms[n])
            if final:
                raise AsmError('undefined symbol %s' % n)
            return '0'
        s = _RE_IDENT.sub(sub, s)
        try:
            return int(eval(s, {'__builtins__': {}}, {}))
        except Exception:
            raise AsmError('bad expression: %r' % s)

    # ---- one instruction -> list of 16-bit words --------------------
    def encode(self, mn, ops, pc, final, site=None):
        # Rn:[ERm] / Rn:disp[ERm]  = DSR prefix "DSR <- Rn" (90nF, verified on the ROM disassembly) followed by the access itself
        for i, o in enumerate(ops):
            m = _RE_DSR.match(o.strip())
            if m and int(m.group(1)) < 16:
                ops2 = list(ops)
                ops2[i] = m.group(2).strip()
                return [0x900F | (int(m.group(1)) << 4)] + self._encode1(mn, ops2, pc + 2, final, site)
        return self._encode1(mn, ops, pc, final, site)

    def _can_short(self, pc, tgt):
        if (tgt >> 16) != (pc >> 16):
            return False
        diff = tgt - (pc + 2)
        if diff & 1:
            return False
        r = diff >> 1
        return -128 <= r <= 127

    def _encode1(self, mn, ops, pc, final, site=None):
        # Lexide long-branch spellings: GJMP = B, GBcc = long conditional jump (= Jcc here)
        mn = mn.upper()
        if mn == 'GJMP':
            mn = 'B'
        else:
            mapped = _GB_MAP.get(mn)
            if mapped is not None:
                mn = mapped
        n = len(ops)

        def imm(tok):
            return self.ev(tok.lstrip('#'), final)

        # --- no operand ---
        if mn in _SIMPLE_INSNS and n == 0:
            return [_SIMPLE_INSNS[mn]]
        if mn in ('INC', 'DEC') and ops == ['[EA]']:
            return [_SIMPLE_INSNS[mn]]

        # --- PUSH / POP ---
        if mn in ('PUSH', 'POP') and n >= 1:
            names = [o.upper() for o in ops]
            if n == 1 and _ereg(names[0]) is not None:
                e = _ereg(names[0])
                return [(0xF000 | (e << 8) | (0x5E if mn == 'PUSH' else 0x1E))]
            if n == 1 and _reg(names[0]) is not None:
                r = _reg(names[0])
                return [0xF000 | (r << 8) | (0x4E if mn == 'PUSH' else 0x0E)]
            mq = _RE_XR.match(names[0]) if n == 1 else None
            if mq:                      # PUSH/POP XRn (n%4==0) / QRn (n%8==0): F0n6E/F0n7E, F0n2E/F0n3E
                k = int(mq.group(2))
                if k % (4 if mq.group(1) == 'XR' else 8) or k > 15:
                    raise AsmError('bad register %s' % names[0])
                low = (0x6E if mq.group(1) == 'XR' else 0x7E) if mn == 'PUSH' else (0x2E if mq.group(1) == 'XR' else 0x3E)
                return [0xF000 | (k << 8) | low]
            bits = 0
            for nm in names:
                if nm == 'EA': bits |= 1
                elif nm == 'LR': bits |= 8
                elif nm in ('PSW', 'EPSW'): bits |= 4
                elif nm in ('PC', 'ELR'): bits |= 2
                else: raise AsmError('bad register list item %s' % nm)
            return [0xF000 | (bits << 8) | (0xCE if mn == 'PUSH' else 0x8E)]

        # --- DSR prefix (Wiz-internal: data segment of the NEXT memory access) ---
        if mn == 'DSRI' and n == 1:
            return [0xE300 | (self.ev(ops[0], final) & 0xFF)]

        # --- branches ---
        if mn in ('B', 'BL') and n == 1:
            e = _ereg(ops[0])
            if e is not None:
                return [0xF002 | (e << 8) | (0 if mn == 'B' else 1)]
            tgt = self.ev(ops[0], final)
            if mn == 'B' and site is not None and site in self._short_sites:
                if final and not self._can_short(pc, tgt):
                    raise AsmError('relaxed B out of range at %04X -> %04X' % (pc, tgt))
                r = ((tgt - (pc + 2)) >> 1) if final else 0
                return [0xC000 | (COND['AL'] << 8) | (r & 0xFF)]
            return [0xF000 | (((tgt >> 16) & 0xF) << 8) | (0 if mn == 'B' else 1), tgt & 0xFFFF]
        if mn == 'JMP' and n == 1:
            return self.encode('B', ops, pc, final, site)
        bc = _BC_MAP.get(mn)
        if bc is not None and n == 1:
            tgt = self.ev(ops[0], final)
            r = (tgt - (pc + 2)) >> 1 if final else 0
            if final and ((tgt - (pc + 2)) & 1 or not -128 <= r <= 127):
                raise AsmError('branch out of range (%d words) at %04X' % (r, pc))
            return [0xC000 | (bc << 8) | (r & 0xFF)]
        jc = _JC_MAP.get(mn)
        if jc is not None and n == 1:
            tgt = self.ev(ops[0], final)
            if site is not None and site in self._short_sites:
                if final and not self._can_short(pc, tgt):
                    raise AsmError('relaxed %s out of range at %04X -> %04X' % (mn, pc, tgt))
                r = ((tgt - (pc + 2)) >> 1) if final else 0
                return [0xC000 | (jc << 8) | (r & 0xFF)]
            inv = jc ^ 1
            # skip the following 2-word B instruction: offset = +2 words
            return [0xC000 | (inv << 8) | 2, 0xF000 | (((tgt >> 16) & 0xF) << 8), tgt & 0xFFFF]

        # --- LEA (EA <- address) ---
        if mn == 'LEA' and n == 1:
            m = _RE_LEA_R.fullmatch(ops[0])
            if m:
                return [0xF00A | (int(m.group(1)) << 4)]
            m = _RE_LEA_DR.fullmatch(ops[0])
            if m:
                return [0xF00B | (int(m.group(2)) << 4), self.ev(m.group(1), final) & 0xFFFF]
            return [0xF00C, self.ev(ops[0], final) & 0xFFFF]

        # --- MUL / DIV ---
        if mn in ('MUL', 'DIV') and n == 2:
            e, r = _ereg(ops[0]), _reg(ops[1])
            if e is None or r is None:
                raise AsmError('%s needs ERn,Rm' % mn)
            return [0xF000 | (e << 8) | (r << 4) | (0x4 if mn == 'MUL' else 0x9)]

        # --- extend / ALU one-operand ---
        if mn == 'EXTBW' and n == 1:
            e = _ereg(ops[0])
            return [0x800F | (((e | 1) << 8)) | (e << 4)]  # 1000_nnn1_nnn0_1111
        if mn in ('NEG', 'DAA', 'DAS') and n == 1:
            r = _reg(ops[0])
            code = {'DAA': 0x1F, 'DAS': 0x3F, 'NEG': 0x5F}[mn]
            return [0x8000 | (r << 8) | code]

        # --- SB / RB / TB ---
        if mn in ('SB', 'RB', 'TB') and n == 1:
            low = {'SB': 0x0, 'RB': 0x2, 'TB': 0x1}[mn]
            m = _RE_BIT_R.fullmatch(ops[0])
            if m:
                return [0xA000 | (int(m.group(1)) << 8) | (int(m.group(2)) << 4) | low]
            m = _RE_BIT_M.fullmatch(ops[0])
            if m:
                return [0xA080 | (int(m.group(2)) << 4) | low, self.ev(m.group(1), final) & 0xFFFF]
            raise AsmError('bad bit operand %s' % ops[0])

        # --- shifts ---
        if mn in SHIFT and n == 2:
            r = _reg(ops[0])
            if ops[1].startswith('#'):
                return [0x9000 | (r << 8) | ((imm(ops[1]) & 7) << 4) | SHIFT[mn]]
            return [0x8000 | (r << 8) | (_reg(ops[1]) << 4) | SHIFT[mn]]

        # --- LEA ---
        # (not used by the compiler; omitted deliberately)

        # --- L / ST ---
        if mn in ('L', 'ST') and n == 2:
            st = (mn == 'ST')
            dst = ops[0]
            src = ops[1]
            if src.upper() in ('[EA]', '[EA+]'):
                src = src.upper()
            r, e = _reg(dst), _ereg(dst)
            if r is None and e is None:
                raise AsmError('%s first operand must be Rn/ERn' % mn)
            sz = 0 if e is None else 2  # low nibble group
            reg = r if e is None else e
            base = (1 if st else 0)
            m = re.fullmatch(r'\[(?i:er)(\d+)\]', src)
            if m:
                k = int(m.group(1))
                if e is None:
                    return [0x9000 | (reg << 8) | (k << 4) | base]
                return [0x9000 | (reg << 8) | (k << 4) | (0x2 + base)]
            if src == '[EA]':
                if e is None:
                    return [0x9000 | (reg << 8) | 0x30 | base]
                return [0x9000 | (reg << 8) | 0x30 | (0x2 + base)]
            if src == '[EA+]':
                if e is None:
                    return [0x9000 | (reg << 8) | 0x50 | base]
                return [0x9000 | (reg << 8) | 0x50 | (0x2 + base)]
            m = re.fullmatch(r'(.+)\[(?i:er)(\d+)\]', src)
            if m:
                k = int(m.group(2))
                d = self.ev(m.group(1), final) & 0xFFFF
                if e is None:
                    return [0x9000 | (reg << 8) | (k << 4) | (0x8 + base), d]
                return [0xA000 | (reg << 8) | (k << 4) | (0x8 + base), d]
            # direct address Dadr
            d = self.ev(src, final) & 0xFFFF
            if e is None:
                return [0x9010 | (reg << 8) | base, d]
            return [0x9010 | (reg << 8) | (0x2 + base), d]

        # --- MOV special registers ---
        if mn == 'MOV' and n == 2:
            a, b = ops[0].upper(), ops[1].upper()
            if a == 'PSW' and b.startswith('#'):
                return [0xE900 | (imm(b) & 0xFF)]
            if a == 'PSW' and _reg(b) is not None:
                return [0xA00B | (_reg(b) << 4)]
            if _reg(a) is not None and b == 'PSW':
                return [0xA003 | (_reg(a) << 8)]
            if _ereg(a) is not None and b == 'SP':
                return [0xA01A | (_ereg(a) << 8)]
            if a == 'SP' and _ereg(b) is not None:
                return [0xA10A | (_ereg(b) << 4)]
        if mn == 'ADD' and n == 2 and ops[0].upper() == 'SP':
            return [0xE100 | (imm(ops[1]) & 0xFF)]

        # --- ALU ---
        if mn in ALU_RR and n == 2:
            r, e = _reg(ops[0]), _ereg(ops[0])
            if r is not None:
                r2 = _reg(ops[1])
                if r2 is not None:
                    return [0x8000 | (r << 8) | (r2 << 4) | ALU_RR[mn]]
                if ops[1].startswith('#') and mn in ALU_IMM:
                    v = imm(ops[1])
                    if not -128 <= v <= 255:
                        raise AsmError('imm8 out of range: %d' % v)
                    return [(ALU_IMM[mn] << 12) | (r << 8) | (v & 0xFF)]
            if e is not None:
                e2 = _ereg(ops[1])
                if e2 is not None and mn in ('ADD', 'MOV', 'CMP'):
                    low = {'ADD': 0x6, 'MOV': 0x5, 'CMP': 0x7}[mn]
                    return [0xF000 | (e << 8) | (e2 << 4) | low]
                if ops[1].startswith('#') and mn in ('ADD', 'MOV'):
                    v = imm(ops[1])
                    if not -64 <= v <= 63:
                        raise AsmError('imm7 out of range: %d (use two MOV Rn,#imm8)' % v)
                    top = 0x80 if mn == 'ADD' else 0x00
                    return [0xE000 | (e << 8) | top | (v & 0x7F)]
        raise AsmError('cannot encode: %s %s' % (mn, ', '.join(ops)))

    # ---- driver ------------------------------------------------------
    def assemble(self, text, base=0):
        # Parse lines once: [(idx, labels, kind, head_u, rest, ops, raw_line)]
        parsed = []
        for idx, raw in enumerate(text.replace('\r', '').split('\n')):
            line = raw.split(';', 1)[0].strip()
            if not line:
                continue
            labels = []
            while True:
                m = _RE_LABEL.match(line)
                if not m:
                    break
                labels.append(m.group(1))
                line = m.group(2)
            if not line:
                parsed.append((idx, labels, 'LABEL', '', '', (), '', False))
                continue
            m = _RE_EQU.match(line)
            if m:
                parsed.append((idx, labels, 'EQU', m.group(1), m.group(2), (), line, False))
                continue
            head, _, rest = line.partition(' ')
            head_u = head.upper()
            rest = rest.strip()
            if head_u in ('ORG', 'DW', 'DB'):
                parts = rest.split(',') if head_u in ('DW', 'DB') else ()
                parsed.append((idx, labels, head_u, head_u, rest, parts, line, False))
            else:
                ops = [o.strip() for o in _RE_SPLIT_OP.split(rest)] if rest else []
                is_rc = (self.relax and len(ops) == 1 and
                         ((head_u in ('B', 'JMP', 'GJMP') and _ereg(ops[0]) is None) or
                          head_u in _JC_MAP or head_u in _GB_MAP))
                parsed.append((idx, labels, 'INSN', head_u, rest, ops, line, is_rc))

        self.syms = {}
        self._short_sites = set()
        fixed_bytes = {}

        def layout(final):
            pc = base
            image = {}
            branch_pcs = []
            for idx, labels, kind, head_u, rest, ops, line, is_relax_cand in parsed:
                for lb in labels:
                    self.syms[lb] = pc
                if kind == 'LABEL':
                    continue
                if kind == 'EQU':
                    if final or idx not in fixed_bytes:
                        self.syms[head_u] = self.ev(rest, final)
                        fixed_bytes[idx] = 0
                    continue
                if kind == 'ORG':
                    pc = self.ev(rest, final)
                    continue
                if kind == 'DW':
                    if not final and idx in fixed_bytes:
                        pc += fixed_bytes[idx]
                        continue
                    if final:
                        for t in ops:
                            v = self.ev(t, True) & 0xFFFF
                            image[pc] = v & 0xFF
                            image[pc + 1] = v >> 8
                            pc += 2
                    else:
                        nbytes = len(ops) * 2
                        fixed_bytes[idx] = nbytes
                        pc += nbytes
                    continue
                if kind == 'DB':
                    if not final and idx in fixed_bytes:
                        pc += fixed_bytes[idx]
                        continue
                    if final:
                        for t in ops:
                            image[pc] = self.ev(t, True) & 0xFF
                            pc += 1
                    else:
                        nbytes = len(ops)
                        fixed_bytes[idx] = nbytes
                        pc += nbytes
                    continue
                if pc & 1:
                    raise AsmError('instruction at odd address %04X: %s' % (pc, line))
                if not final and not is_relax_cand and idx in fixed_bytes:
                    pc += fixed_bytes[idx]
                    continue
                if is_relax_cand and not final:
                    branch_pcs.append((idx, pc, ops[0]))
                    if idx in self._short_sites:
                        pc += 2
                    else:
                        pc += 4 if head_u in ('B', 'JMP', 'GJMP') else 6
                    continue
                try:
                    words = self.encode(head_u, ops, pc, final, site=idx)
                except AsmError as ex:
                    raise AsmError('%s  [%s]' % (ex, line))
                if final:
                    for w in words:
                        image[pc] = w & 0xFF
                        image[pc + 1] = (w >> 8) & 0xFF
                        pc += 2
                else:
                    nbytes = len(words) * 2
                    fixed_bytes[idx] = nbytes
                    pc += nbytes
            return image, branch_pcs

        # Initial pessimistic layout (all B/Jcc long) so every symbol is defined.
        layout(False)
        if self.relax:
            # Monotonic relaxation: shrink intra-segment branches that fit in [-128, 127] words.
            # Shrinking can only decrease or preserve intra-segment distances (never break a
            # previously shrunk branch unless an ORG sits inside, which we double-check).
            for _ in range(12):
                _, cands = layout(False)
                newly = set()
                for idx, pc, target_expr in cands:
                    if idx in self._short_sites:
                        continue
                    try:
                        tgt = self.ev(target_expr, True)
                    except AsmError:
                        continue
                    if self._can_short(pc, tgt):
                        newly.add(idx)
                if not newly:
                    break
                self._short_sites |= newly
        image, _ = layout(True)
        return image


def to_bin(image, size=None):
    top = max(image) + 1
    if size:
        top = max(top, size)
    out = bytearray(b'\xFF' * top)
    for a, v in image.items():
        out[a] = v
    return bytes(out)


if __name__ == '__main__':
    src = open(sys.argv[1], encoding='utf8').read()
    a = Assembler(sys.argv[3] if len(sys.argv) > 3 else 'nX-U8/100')   # usage: u8asm.py in.asm out.bin [core]
    img = a.assemble(src)
    open(sys.argv[2], 'wb').write(to_bin(img))
    print('%d bytes' % len(img))
