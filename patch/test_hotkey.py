"""Emulator test for the one-key KVM hotkey (mkpatch.py hook 3).
Runs the start of the OSD main loop 9:7F75 of the PATCHED image (up to 9:7F78, the instruction after the
hooked one) and compares it with the ORIGINAL firmware:
  * key 7 (function key nearest the joystick), PBP off (CEC3 = 0), no menu open (D21E:D21F = 0), mode 2
    (display setting / searching) or 3 (active): exactly the same calls, arguments and XDATA writes as the
    original OSD input list (9:C97D) makes when you pick the new input and press OK; then the key is marked
    used (D221 = 0Ah) and the loop goes on at 9:7F78 with R7 = mode and a balanced stack;
  * every other key and every other situation: the loop goes on at 9:7F78 exactly like the original.
Usage: test_hotkey.py ORIGINAL.bin PATCHED.bin [A B]   (A B = HOTKEY_A HOTKEY_B, default 2 3)"""
import sys, random
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
from emu8051 import Cpu, Stop

orig = open(sys.argv[1], 'rb').read()
patched = open(sys.argv[2], 'rb').read()
HA, HB = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (2, 3)
fails = []

WATCH = (0xD20D, 0xD20E, 0xCE75, 0xC9C3, 0xD232, 0xD220, 0xD221)


def clobber(c):
    for i in range(8): c.setr(i, random.randrange(256))
    c.a = random.randrange(256); c.b = random.randrange(256)
    c.dptr = random.randrange(0x10000); c.c = random.randrange(2)


def run(fw, entry, key, cur, mode, status, cec3=0, f837=0xFF, e123=0, d20e=None, osd=(0, 0)):
    x = {0xD21E: osd[0], 0xD21F: osd[1], 0xD21B: 0, 0xD221: key, 0xCE75: cur, 0xCEC3: cec3, 0xD20D: 0, 0xD20E: cur if d20e is None else d20e,
         0xC9C3: 0x55, 0xD232: 0xFF, 0xD220: 0x00}
    c = Cpu(fw, 9); c.xram = x; clobber(c); c.iram[0x20] = 0
    log = []

    def rec(name, regs=(), ret=None):
        def f(c):
            log.append((name,) + tuple(c.r(r) for r in regs))
            clobber(c)
            if ret: ret(c)
            return 'ret'
        return f

    def set_input(c):
        log.append(('SetInput', c.r(7), x[0xCE75])); clobber(c); return 'ret'

    def menu(name):
        def f(c): raise Stop(name)
        return f

    c.hooks = {
        0x265C: rec('mode', (), lambda c: c.setr(7, mode)),          # -> 0:FDE6 power/OSD mode
        0x23B6: rec('status', (7,), lambda c: c.setr(7, status)),    # -> 0:FC9B signal status of display R7
        0x23DA: rec('F6A4', (), lambda c: c.setr(7, 0)),             # -> 3:F6A4 (CEC3 = 0 -> 0)
        0x2314: rec('F837', (), lambda c: c.setr(7, f837)),
        0x2782: rec('E123', (), lambda c: setattr(c, 'c', e123)),
        0x2512: rec('FC3D', (3, 5, 7)),
        0x2662: rec('FE4B', (7,)),
        0x25B4: rec('FE1F', (7,)),
        0x258A: rec('FD75'),
        0x2506: rec('FABB'),
        0x2776: set_input,
        0x250C: rec('FEEE', (7,)),
        0x252A: rec('AB1B', (7,)),
        0x0B68: rec('E99E', (), lambda c: c.setr(7, 3)),
        0x26E0: rec('F13D', (7,)),
        0x27F4: menu('open input page'),
        0x27FA: menu('open quick menu'),
    }
    sp0 = c.sp
    try:
        r = c.run(entry, {0x7F78})
        if r == 0x7F78: end = ('loop goes on', c.r(7), c.sp == sp0 + 2)
        else: end = 'returned' if r == 'returned' and c.sp == sp0 else f'bad return {r} sp {c.sp:02X}/{sp0:02X}'
    except Stop as s:
        end = s.args[0]
    return log, end, {a: x[a] for a in WATCH}, c.iram[0x20] & 1


def check(cond, msg):
    if not cond: fails.append(msg)


def target(cur):
    return HB if cur == HA else HA


n = 0
check(patched[0x9F000:0x9FF00] == orig[0x9F000:0x9FF00], 'OSD key handler 9:F000 area must be original')
for trial in range(20):
    for cur in range(4):
        for mode in range(7):
            for cec3 in (0, 1):
                for osd in ((0, 0), (0, 1), (0, 0x83), (0, 0x8D), (1, 0)):
                    for key in list(range(10)):
                        n += 1
                        p = run(patched, 0x7F75, key, cur, mode, 4, cec3, osd=osd)
                        o = run(orig, 0x7F75, key, cur, mode, 4, cec3, osd=osd)
                        check(o[0] == [('mode',)] and o[1] == ('loop goes on', mode, True), f'original start {o}')
                        if key == 7 and cec3 == 0 and osd == (0, 0) and mode in (2, 3):
                            t = target(cur)
                            ref = run(orig, 0xC97D, 0, cur, mode, 4, d20e=t)
                            check(p[0] == [('mode',)] + ref[0] + [('mode',)], f'calls cur {cur} mode {mode}: {p[0]} vs {ref[0]}')
                            check(ref[1] == 'returned' and p[1] == o[1], f'end {p[1]} vs {o[1]}')
                            want = dict(ref[2]); want[0xD221] = 0x0A
                            check(p[2] == want, f'xdata cur {cur}: {p[2]} vs {want}')
                            check(p[3] == ref[3] == 1, 'bit 20h.0')
                            check(p[2][0xCE75] == t and ('SetInput', t, t) in p[0], f'new input {p[2][0xCE75]} want {t}')
                        elif key == 7 and cec3 == 0 and osd == (0, 0):
                            # the stub read the mode once more (a pure getter); everything else identical
                            check(p[0] == [('mode',)] + o[0] and p[1:] == o[1:], f'key 7 mode {mode}: {p} vs {o}')
                        else:
                            check(p == o, f'key {key} cur {cur} mode {mode} osd {osd}: {p} vs {o}')

for cur in range(4):
    p = run(patched, 0x7F75, 7, cur, 3, 4)
    print(f'input {cur} + key 7, mode 3 -> {[e for e in p[0] if e[0] == "SetInput"]}  D220={p[2][0xD220]:02X} D221={p[2][0xD221]:02X} {p[1]}')
for mode, osd, what in ((2, (0, 0), 'mode 2 searching'), (1, (0, 0), 'mode 1'), (4, (0, 0), 'mode 4 power saving'),
                        (3, (0, 1), 'quick menu open'), (3, (0, 0x8D), 'input list open')):
    p = run(patched, 0x7F75, 7, 3, mode, 4, osd=osd)
    print(f'input 3 + key 7, {what} -> {[e for e in p[0] if e[0] == "SetInput"] or p[1]}')
print(f'{n} cases, hotkey {HA} <-> {HB}')
print('ALL PASS' if not fails else f'{len(fails)} FAILURES:\n' + '\n'.join(sorted(set(fails))[:20]))
