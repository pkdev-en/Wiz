import os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
top = os.path.dirname(os.path.dirname(here))
sys.path.insert(0, os.path.join(top, 'core'))
from u8asm import Assembler, to_bin
from targets import get_target

if len(sys.argv) < 2:
    sys.exit(__doc__)
out = sys.argv[2] if len(sys.argv) > 2 else 'rom_880btg_app.bin'
a = Assembler(get_target('cwapp').core)
code = to_bin(a.assemble(open(os.path.join(here, 'frame_880btg.asm'), encoding='utf8').read()))[0x58000:]
rom = bytearray(open(os.path.join(top, 'rop', '880btg', 'rom.bin'), 'rb').read())
assert set(rom[0x58000:0x58000 + len(code)]) == {255}, 'vung 5:8000 ko trong'
rom[0x58000:0x58000 + len(code)] = code
pre = out + '.pre'
open(pre, 'wb').write(rom)
p = lambda n: os.path.join(here, n)
subprocess.check_call([sys.argv[1], '--model', '880', pre, out, '--modes', '1', '--code', 'E1',
                       '--icon', p('icon.png'), '--name', p('t0.png'), '--name', p('t1.png'), '--entry', '58000'])
os.remove(pre)

# hmmmm