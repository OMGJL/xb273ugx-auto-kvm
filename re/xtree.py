"""Walk the call tree from a function and list XDATA constants it touches (MOV DPTR,#imm).
Usage: xtree.py FW BANK:ADDR [LO HI]   (default range C900-CBFF, the Keil large-model local area)
Follows jumps, branches, calls and bank trampolines. Stops at JMP @A+DPTR (jump tables) and reports them."""
import sys
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
from dis8051 import dis1, tramp

d = open(sys.argv[1], 'rb').read()
lo, hi = (int(sys.argv[3], 16), int(sys.argv[4], 16)) if len(sys.argv) > 4 else (0xC900, 0xCBFF)


def off(bank, addr):
    return addr if addr < 0x4700 else bank * 0x10000 + addr


def walk(entry):
    bank, addr = (int(x, 16) for x in entry.split(':'))
    seen, funcs, todo = set(), set(), [(bank, addr)]
    uses, jt = {}, []
    while todo:
        b, a = todo.pop()
        o = off(b, a)
        if o in seen:
            continue
        while True:
            if o in seen:
                break
            seen.add(o)
            n, txt, tgt = dis1(d, o)
            op = d[o]
            pc = o & 0xFFFF
            where = f'{b:X}:{pc:04X}' if pc >= 0x4700 else f'0:{pc:04X}'
            if op == 0x90:
                v = d[o + 1] << 8 | d[o + 2]
                if lo <= v <= hi:
                    uses.setdefault(v, []).append(where)
            if op in (0x12, 0x02) or (op & 0x1F) in (0x01, 0x11):
                t = tramp(d, tgt) if tgt is not None and tgt < 0x4700 else None
                if t:
                    tb, ta = (int(x, 16) for x in t.split(':'))
                    funcs.add(t); todo.append((tb, ta))
                else:
                    if op in (0x12,) or (op & 0x1F) == 0x11:
                        funcs.add(f'{b:X}:{tgt:04X}')
                    todo.append((b, tgt))
                if op in (0x02,) or (op & 0x1F) == 0x01:
                    break
            elif op == 0x73:
                jt.append(where); break
            elif op in (0x22, 0x32):
                break
            elif op == 0x80:
                todo.append((b, tgt)); break
            elif tgt is not None:
                todo.append((b, tgt))
            o += n
    return uses, funcs, jt


if __name__ == '__main__':
    uses, funcs, jt = walk(sys.argv[2])
    print(f'{sys.argv[2]}: {len(funcs)} callees, jump tables at {jt}')
    for v in sorted(uses):
        print(f'  {v:04X}  ({len(uses[v])}x, e.g. {uses[v][0]})')
