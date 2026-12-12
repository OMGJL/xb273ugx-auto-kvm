"""Cross-reference helper for banked 8051 firmware.
Usage: xref.py FW BANK:ADDR [...]
Finds: trampolines in common area that jump to BANK:ADDR, and LCALL/LJMP to the target
(direct within the same bank, or via trampoline from any bank)."""
import sys, re

d = open(sys.argv[1], 'rb').read()
NB = len(d) // 0x10000
COMMON_END = 0x4700


def trampolines_to(bank, addr):
    stub = 0x085F + 0x13 * bank
    pat = bytes([0x90, addr >> 8, addr & 255, 0x02, stub >> 8, stub & 255])
    return [m.start() for m in re.finditer(re.escape(pat), d[:COMMON_END])]


def calls_to(addr, banks):
    out = []
    for b in banks:
        base = b * 0x10000
        seg = d[base:base + 0x10000]
        for opc, name in ((0x12, 'LCALL'), (0x02, 'LJMP')):
            pat = bytes([opc, addr >> 8, addr & 255])
            for m in re.finditer(re.escape(pat), seg):
                out.append(f'{b:X}:{m.start():04X} {name}')
    return out


for arg in sys.argv[2:]:
    bank, addr = arg.split(':')
    bank = int(bank, 16); addr = int(addr, 16)
    print(f'== {bank:X}:{addr:04X}')
    if addr < COMMON_END:
        print('  common-area target; calls from all banks:')
        hits = calls_to(addr, range(NB))
        print('  ', hits[:60])
        continue
    print('  direct (same bank):', calls_to(addr, [bank])[:40])
    for t in trampolines_to(bank, addr):
        hits = calls_to(t, range(NB))
        # common area is duplicated in each bank; keep bank 0 copy + banked-area hits
        hits = [h for h in hits if h.startswith('0:') or int(h.split(':')[1].split()[0], 16) >= COMMON_END]
        print(f'  via trampoline 0:{t:04X}:', hits[:60])
