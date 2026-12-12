"""Emulate the patched firmware paths with a fake EEPROM and walk through a user story.
  SetInput   = 8:FE6A (patched hook at 8:FE84 -> 8:FF00)
  USB menu   = 9:BEDC (patched hook at 9:BF01 -> 9:FF00)
Also checks that, apart from the USB logic, the original behaviour is unchanged (same args to E:D634,
same carry back from the USB menu handler, balanced stack).
Usage: test_autokvm.py ORIGINAL.bin PATCHED.bin"""
import sys, random
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
from emu8051 import Cpu, Stop

orig = open(sys.argv[1], 'rb').read()
patched = open(sys.argv[2], 'rb').read()
fails = []


def clobber(c):
    for i in range(8): c.setr(i, random.randrange(256))
    c.a = random.randrange(256); c.b = random.randrange(256)
    c.dptr = random.randrange(0x10000); c.c = random.randrange(2)


class Monitor:
    def __init__(self, fw, eeprom_fill):
        self.fw = fw
        self.x = {0xCEBD: 0, 0xCE75: 2, 0xC99B: 0, 0xFE0B: 1, 0xD206: 0, 0xD207: 0}
        for i in range(4): self.x[0xD327 + i] = 0x50 + i
        self.ee = {a: eeprom_fill for a in range(0x200)}
        self.queue, self.applied, self.eewrites = [], [], []

    def cpu(self, bank):
        c = Cpu(self.fw, bank); c.xram = self.x; clobber(c)
        def ee_write(c):                                   # 0:005E (R6:R7 addr, R3:R2:R1 ptr, R4:R5 len)
            a = c.r(6) << 8 | c.r(7); p = c.r(2) << 8 | c.r(1); n = c.r(4) << 8 | c.r(5)
            assert c.r(3) == 1 and n == 1
            self.ee[a] = self.x[p]; self.eewrites.append((a, self.x[p])); clobber(c); c.c = 0; return 'ret'
        def ee_read(c):                                    # 0x271C -> 0:DB3B
            a = c.r(6) << 8 | c.r(7); p = c.r(2) << 8 | c.r(1)
            assert c.r(3) == 1 and (c.r(4) << 8 | c.r(5)) == 1
            self.x[p] = self.ee[a]; clobber(c); return 'ret'
        def queue(c):                                      # 0x0B6E -> QueueAdd
            self.queue.append((c.r(5), c.r(6) << 8 | c.r(7))); clobber(c); return 'ret'
        def f6a4(c): clobber(c); c.setr(7, 0x20); return 'ret'
        def apply_usb(c):                                  # 0x25AE -> E:A18B, returns carry
            self.applied.append((self.x[0xCEBD], self.x[0xFE0B])); clobber(c); c.c = self.carry; return 'ret'
        def switch(c): raise Stop(('switch', c.r(7), c.r(5), c.sp))
        c.hooks = {0x005E: ee_write, 0x271C: ee_read, 0x0B6E: queue, 0x23DA: f6a4, 0x25AE: apply_usb, 0x2A16: switch}
        return c

    def set_input(self, inp):                              # what the OSD menu does: CE75 = inp; SetInput(inp)
        self.x[0xCE75] = inp
        c = self.cpu(8); c.setr(7, inp); sp0 = c.sp + 2
        try: c.run(0xFE6A, set())
        except Stop as s:
            _, r7, r5, sp = s.args[0]
            return (r7, r5, sp == sp0)
        raise RuntimeError('switch not reached')

    def menu_usb(self, new):                               # OSD USB Port Select changed to `new`
        self.x[0xD206] = 0; self.x[0xD207] = new
        self.carry = random.randrange(2)
        c = self.cpu(9); sp0 = c.sp
        r = c.run(0xBEDC, set())
        return (r == 'returned', c.c == self.carry, c.sp == sp0 - 2 + 2)


def check(cond, msg):
    if not cond: fails.append(msg)


def story(fill):
    m, o = Monitor(patched, fill), Monitor(orig, fill)
    def step(inp, want_usb, want_queue):
        m.queue.clear(); o.queue.clear()
        r = m.set_input(inp); ro = o.set_input(inp)
        check(r[:2] == ro[:2] == (0x20, 0x50 + inp) and r[2], f'[{fill:02X}] switch args/stack input {inp}: {r} vs {ro}')
        check(m.x[0xCEBD] == want_usb, f'[{fill:02X}] input {inp}: CEBD {m.x[0xCEBD]} want {want_usb}')
        check(m.queue == ([(0x12, 100)] if want_queue else []), f'[{fill:02X}] input {inp}: queue {m.queue}')
        print(f'  SetInput({inp})  -> USB {"BC"[m.x[0xCEBD]]}  queue={m.queue}')
    def menu(new, inp):
        m.applied.clear(); m.eewrites.clear(); o.applied.clear()
        o.x[0xCEBD] = m.x[0xCEBD]; o.x[0xCE75] = m.x[0xCE75]
        r = m.menu_usb(new); ro = o.menu_usb(new)
        check(all(ro) and o.applied == m.applied, f'[{fill:02X}] original menu path differs {ro} {o.applied}')
        check(all(r), f'[{fill:02X}] menu return/carry/stack {r}')
        check(m.applied == [(new, 0 if new else 1)], f'[{fill:02X}] menu applied {m.applied}')
        check(m.x[0xCEBD] == new, f'[{fill:02X}] CEBD after menu {m.x[0xCEBD]}')
        check(m.eewrites == [(0x1F0 + inp, 0xA0 | new)], f'[{fill:02X}] eeprom writes {m.eewrites}')
        print(f'  menu USB={"BC"[new]} on input {inp} -> EEPROM writes {[(hex(a), hex(v)) for a, v in m.eewrites]}')
    print(f'EEPROM slots initially 0x{fill:02X}:')
    step(3, 1, True)          # fresh: DP ALT defaults to C
    menu(0, 3)                # user wants B on DP ALT
    step(2, 0, False)         # DP never set: default B, already B
    menu(1, 2)                # user wants C on DP
    step(3, 0, True)          # DP ALT remembers B
    step(2, 1, True)          # DP remembers C
    step(0, 0, True)          # HDMI1 never set: default B
    step(0, 0, False)         # same input again: nothing to do
    step(2, 1, True)
    menu(0, 2)                # change mind: DP back to B
    step(3, 0, False)
    step(2, 0, False)


for trial in range(10):
    quiet = trial > 0
    if quiet:
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            for fill in (0xFF, 0x00, 0xA5): story(fill)
    else:
        for fill in (0xFF, 0x00, 0xA5): story(fill)
print('ALL PASS' if not fails else f'{len(fails)} FAILURES:\n' + '\n'.join(sorted(set(fails))[:20]))
