"""Minimal 8051 disassembler for banked Realtek scaler firmware (64 KiB banks).
Usage: dis8051.py FW FILEOFFSET_HEX COUNT_HEX
Addresses shown as bank:addr where addr = fileoffset & 0xFFFF."""
import sys

# (mnemonic template, length). Operand codes: d=direct, #=imm8, ##=imm16, r=rel8, a11, a16, b=bit
OPS = {}
def op(code, text, n): OPS[code] = (text, n)

for i in range(8):
    base = i * 0x20
    op(base + 0x01, 'AJMP a11', 2); op(base + 0x11, 'ACALL a11', 2)
regs = ['R%d' % i for i in range(8)]
def row(hi, name, extra=''):
    op(hi + 4, f'{name} A,#i' if name not in ('INC', 'DEC') else f'{name} A', 2 if name not in ('INC', 'DEC') else 1)
    op(hi + 5, f'{name} A,d' if name not in ('INC', 'DEC') else f'{name} d', 2)
    op(hi + 6, f'{name} A,@R0' if name not in ('INC', 'DEC') else f'{name} @R0', 1)
    op(hi + 7, f'{name} A,@R1' if name not in ('INC', 'DEC') else f'{name} @R1', 1)
    for r in range(8):
        op(hi + 8 + r, f'{name} A,R{r}' if name not in ('INC', 'DEC') else f'{name} R{r}', 1)
row(0x00, 'INC'); row(0x10, 'DEC'); row(0x20, 'ADD'); row(0x30, 'ADDC')
row(0x40, 'ORL'); row(0x50, 'ANL'); row(0x60, 'XRL'); row(0x90, 'SUBB')
op(0x00, 'NOP', 1); op(0x02, 'LJMP a16', 3); op(0x03, 'RR A', 1)
op(0x10, 'JBC b,r', 3); op(0x12, 'LCALL a16', 3); op(0x13, 'RRC A', 1)
op(0x20, 'JB b,r', 3); op(0x22, 'RET', 1); op(0x23, 'RL A', 1)
op(0x30, 'JNB b,r', 3); op(0x32, 'RETI', 1); op(0x33, 'RLC A', 1)
op(0x40, 'JC r', 2); op(0x42, 'ORL d,A', 2); op(0x43, 'ORL d,#i', 3)
op(0x50, 'JNC r', 2); op(0x52, 'ANL d,A', 2); op(0x53, 'ANL d,#i', 3)
op(0x60, 'JZ r', 2); op(0x62, 'XRL d,A', 2); op(0x63, 'XRL d,#i', 3)
op(0x70, 'JNZ r', 2); op(0x72, 'ORL C,b', 2); op(0x73, 'JMP @A+DPTR', 1)
op(0x74, 'MOV A,#i', 2); op(0x75, 'MOV d,#i', 3); op(0x76, 'MOV @R0,#i', 2); op(0x77, 'MOV @R1,#i', 2)
for r in range(8): op(0x78 + r, f'MOV R{r},#i', 2)
op(0x80, 'SJMP r', 2); op(0x82, 'ANL C,b', 2); op(0x83, 'MOVC A,@A+PC', 1); op(0x84, 'DIV AB', 1)
op(0x85, 'MOV D2,D1', 3); op(0x86, 'MOV d,@R0', 2); op(0x87, 'MOV d,@R1', 2)
for r in range(8): op(0x88 + r, f'MOV d,R{r}', 2)
op(0x90, 'MOV DPTR,#ii', 3); op(0x92, 'MOV b,C', 2); op(0x93, 'MOVC A,@A+DPTR', 1)
op(0xA0, 'ORL C,/b', 2); op(0xA2, 'MOV C,b', 2); op(0xA3, 'INC DPTR', 1); op(0xA4, 'MUL AB', 1); op(0xA5, '???', 1)
op(0xA6, 'MOV @R0,d', 2); op(0xA7, 'MOV @R1,d', 2)
for r in range(8): op(0xA8 + r, f'MOV R{r},d', 2)
op(0xB0, 'ANL C,/b', 2); op(0xB2, 'CPL b', 2); op(0xB3, 'CPL C', 1)
op(0xB4, 'CJNE A,#i,r', 3); op(0xB5, 'CJNE A,d,r', 3); op(0xB6, 'CJNE @R0,#i,r', 3); op(0xB7, 'CJNE @R1,#i,r', 3)
for r in range(8): op(0xB8 + r, f'CJNE R{r},#i,r', 3)
op(0xC0, 'PUSH d', 2); op(0xC2, 'CLR b', 2); op(0xC3, 'CLR C', 1); op(0xC4, 'SWAP A', 1)
op(0xC5, 'XCH A,d', 2); op(0xC6, 'XCH A,@R0', 1); op(0xC7, 'XCH A,@R1', 1)
for r in range(8): op(0xC8 + r, f'XCH A,R{r}', 1)
op(0xD0, 'POP d', 2); op(0xD2, 'SETB b', 2); op(0xD3, 'SETB C', 1); op(0xD4, 'DA A', 1)
op(0xD5, 'DJNZ d,r', 3); op(0xD6, 'XCHD A,@R0', 1); op(0xD7, 'XCHD A,@R1', 1)
for r in range(8): op(0xD8 + r, f'DJNZ R{r},r', 2)
op(0xE0, 'MOVX A,@DPTR', 1); op(0xE2, 'MOVX A,@R0', 1); op(0xE3, 'MOVX A,@R1', 1); op(0xE4, 'CLR A', 1)
op(0xE5, 'MOV A,d', 2); op(0xE6, 'MOV A,@R0', 1); op(0xE7, 'MOV A,@R1', 1)
for r in range(8): op(0xE8 + r, f'MOV A,R{r}', 1)
op(0xF0, 'MOVX @DPTR,A', 1); op(0xF2, 'MOVX @R0,A', 1); op(0xF3, 'MOVX @R1,A', 1); op(0xF4, 'CPL A', 1)
op(0xF5, 'MOV d,A', 2); op(0xF6, 'MOV @R0,A', 1); op(0xF7, 'MOV @R1,A', 1)
for r in range(8): op(0xF8 + r, f'MOV R{r},A', 1)

SFR = {0x80: 'P0', 0x81: 'SP', 0x82: 'DPL', 0x83: 'DPH', 0x87: 'PCON', 0x88: 'TCON', 0x89: 'TMOD',
       0x90: 'P1', 0x98: 'SCON', 0x99: 'SBUF', 0xA0: 'P2', 0xA8: 'IE', 0xB0: 'P3', 0xB8: 'IP',
       0xD0: 'PSW', 0xE0: 'ACC', 0xF0: 'B'}


def dname(v):
    return SFR.get(v, f'{v:02X}h')


def bname(v):
    if v < 0x80:
        return f'{0x20 + v // 8:02X}h.{v % 8}'
    byte = v & 0xF8
    return f'{SFR.get(byte, "%02Xh" % byte)}.{v & 7}'


def dis1(data, off):
    """Returns (length, text, target_or_None). off = file offset."""
    b = data[off]
    text, n = OPS.get(b, (f'DB {b:02X}h', 1))
    pc = off & 0xFFFF
    args = data[off + 1:off + n]
    tgt = None
    nxt = pc + n
    if b == 0x85:   # MOV dest,src encoded src first
        return n, f'MOV {dname(args[1])},{dname(args[0])}', None
    out = text
    ai = 0
    def take():
        nonlocal ai
        v = args[ai]; ai += 1; return v
    res = ''
    i = 0
    while i < len(out):
        if out.startswith('a11', i):
            v = ((nxt & 0xF800) | ((b >> 5) << 8) | take()); tgt = v; res += f'{v:04X}'; i += 3
        elif out.startswith('a16', i):
            v = take() << 8; v |= take(); tgt = v; res += f'{v:04X}'; i += 3
        elif out.startswith('#ii', i):
            v = take() << 8; v |= take(); res += f'#{v:04X}h'; i += 3
        elif out.startswith('#i', i):
            res += f'#{take():02X}h'; i += 2
        elif out[i] == 'd' and (i == 0 or not out[i - 1].isalpha()) and (i + 1 >= len(out) or not out[i + 1].isalpha()):
            res += dname(take()); i += 1
        elif out[i] == 'b' and (i == 0 or not out[i - 1].isalpha()) and (i + 1 >= len(out) or not out[i + 1].isalpha()):
            res += bname(take()); i += 1
        elif out[i] == 'r' and (i == 0 or not out[i - 1].isalpha()) and (i + 1 >= len(out) or not out[i + 1].isalnum()):
            rel = take(); rel = rel - 256 if rel > 127 else rel; v = (nxt + rel) & 0xFFFF; tgt = v; res += f'{v:04X}'; i += 1
        else:
            res += out[i]; i += 1
    return n, res, tgt


def tramp(data, addr):
    """If addr (common area) is a Keil bank trampoline 'MOV DPTR,#x; LJMP stub', return 'bank:x'."""
    if addr >= 0x4700 or data[addr] != 0x90 or data[addr + 3] != 0x02:
        return None
    tgt = data[addr + 1] << 8 | data[addr + 2]
    stub = data[addr + 4] << 8 | data[addr + 5]
    k, r = divmod(stub - 0x085F, 0x13)
    if r or not 0 <= k < 32:
        return None
    return f'{k:X}:{tgt:04X}'


def disasm(data, start, count):
    off = start
    end = start + count
    bank = start >> 16
    while off < end:
        n, txt, tgt = dis1(data, off)
        hx = ' '.join(f'{x:02X}' for x in data[off:off + n])
        note = ''
        if tgt is not None and data[off] in (0x12, 0x02):
            t = tramp(data, tgt)
            if t:
                note = f'   ; -> {t}'
        print(f'{bank:X}:{off & 0xFFFF:04X}  {hx:<9}  {txt}{note}')
        off += n


if __name__ == '__main__':
    data = open(sys.argv[1], 'rb').read()
    disasm(data, int(sys.argv[2], 16), int(sys.argv[3], 16))
