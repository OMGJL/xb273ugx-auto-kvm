"""Small 8051 interpreter for function-level tests of banked firmware code.
Implements the common subset of opcodes; anything else raises so a test can't silently pass.
Calls/jumps to addresses in `hooks` run Python callbacks instead of firmware code."""


class Stop(Exception):
    pass


class Cpu:
    def __init__(self, fw, bank):
        self.fw, self.bank = fw, bank
        self.iram = bytearray(256)
        self.xram = {}
        self.pc = 0; self.a = 0; self.b = 0; self.c = 0; self.dptr = 0
        self.sp = 0x60
        self.psw_rest = 0
        self.hooks = {}           # addr -> fn(cpu); fn returns 'ret' (simulate RET) or raises Stop
        self.trace = []
        self.steps = 0

    # registers (bank 0)
    def r(self, n): return self.iram[n]
    def setr(self, n, v): self.iram[n] = v & 0xFF

    def code(self, a):
        return self.fw[a] if a < 0x4700 else self.fw[self.bank * 0x10000 + a]

    def xr(self, a):
        if a not in self.xram: raise KeyError(f'read of uninitialised XDATA {a:04X} at pc {self.pc:04X}')
        return self.xram[a]

    def xw(self, a, v): self.xram[a] = v & 0xFF

    def dget(self, d):
        if d == 0xD0: return (self.c << 7) | self.psw_rest
        return {0xE0: self.a, 0xF0: self.b, 0x81: self.sp, 0x82: self.dptr & 0xFF, 0x83: self.dptr >> 8}.get(d, self.iram[d]) if d >= 0x80 else self.iram[d]

    def dset(self, d, v):
        v &= 0xFF
        if d < 0x80: self.iram[d] = v
        elif d == 0xE0: self.a = v
        elif d == 0xF0: self.b = v
        elif d == 0xD0:
            self.c = v >> 7; self.psw_rest = v & 0x7F
            if v & 0x18: raise NotImplementedError('register bank switch')
        elif d == 0x81: self.sp = v
        elif d == 0x82: self.dptr = (self.dptr & 0xFF00) | v
        elif d == 0x83: self.dptr = (self.dptr & 0xFF) | v << 8
        else: raise NotImplementedError(f'SFR {d:02X}')

    def push(self, v): self.sp = (self.sp + 1) & 0xFF; self.iram[self.sp] = v & 0xFF
    def pop(self): v = self.iram[self.sp]; self.sp = (self.sp - 1) & 0xFF; return v

    def ret(self):
        hi = self.pop(); lo = self.pop(); self.pc = hi << 8 | lo

    def rel(self, off): o = self.code(off); return o - 256 if o > 127 else o

    def goto(self, tgt, call):
        if call:
            ret = self.pc
            self.push(ret & 0xFF); self.push(ret >> 8)
        self.pc = tgt
        if tgt in self.hooks:
            self.trace.append(('call' if call else 'jmp', tgt))
            res = self.hooks[tgt](self)
            if res == 'ret':
                self.ret()   # call: back to caller; tail jump: back to our caller's caller

    def step(self):
        self.steps += 1
        if self.steps > 100000: raise RuntimeError('runaway')
        pc = self.pc; op = self.code(pc)
        n1 = self.code(pc + 1) if True else 0
        if op == 0x00: self.pc += 1
        elif op == 0x02: self.pc += 3; self.goto(self.code(pc + 1) << 8 | self.code(pc + 2), False)
        elif op == 0x12: self.pc += 3; self.goto(self.code(pc + 1) << 8 | self.code(pc + 2), True)
        elif op == 0x22: self.ret()
        elif op == 0x04: self.a = (self.a + 1) & 0xFF; self.pc += 1
        elif op == 0x14: self.a = (self.a - 1) & 0xFF; self.pc += 1
        elif 0x08 <= op <= 0x0F: self.setr(op - 8, self.r(op - 8) + 1); self.pc += 1
        elif 0x18 <= op <= 0x1F: self.setr(op - 0x18, self.r(op - 0x18) - 1); self.pc += 1
        elif op == 0x60: self.pc += 2; self.pc += self.rel(pc + 1) if self.a == 0 else 0
        elif op == 0x70: self.pc += 2; self.pc += self.rel(pc + 1) if self.a != 0 else 0
        elif op == 0x40: self.pc += 2; self.pc += self.rel(pc + 1) if self.c else 0
        elif op == 0x50: self.pc += 2; self.pc += self.rel(pc + 1) if not self.c else 0
        elif op == 0x80: self.pc += 2 + self.rel(pc + 1)
        elif op == 0x74: self.a = n1; self.pc += 2
        elif 0x78 <= op <= 0x7F: self.setr(op - 0x78, n1); self.pc += 2
        elif 0xE8 <= op <= 0xEF: self.a = self.r(op - 0xE8); self.pc += 1
        elif 0xF8 <= op <= 0xFF: self.setr(op - 0xF8, self.a); self.pc += 1
        elif 0x68 <= op <= 0x6F: self.a ^= self.r(op - 0x68); self.pc += 1
        elif 0x28 <= op <= 0x2F:
            s = self.a + self.r(op - 0x28); self.c = s > 0xFF; self.a = s & 0xFF; self.pc += 1
        elif op == 0x24: s = self.a + n1; self.c = s > 0xFF; self.a = s & 0xFF; self.pc += 2
        elif op == 0x34: s = self.a + n1 + self.c; self.c = s > 0xFF; self.a = s & 0xFF; self.pc += 2
        elif op == 0x54: self.a &= n1; self.pc += 2
        elif op == 0x44: self.a |= n1; self.pc += 2
        elif op == 0x64: self.a ^= n1; self.pc += 2
        elif op == 0x94: s = self.a - n1 - self.c; self.c = s < 0; self.a = s & 0xFF; self.pc += 2
        elif op in (0xD2, 0xC2) and n1 < 0x80:            # SETB/CLR bit in IRAM 20h-2Fh
            byte, bit = 0x20 + (n1 >> 3), n1 & 7
            v = self.iram[byte] | (1 << bit) if op == 0xD2 else self.iram[byte] & ~(1 << bit)
            self.iram[byte] = v & 0xFF; self.pc += 2
        elif op == 0xC3: self.c = 0; self.pc += 1
        elif op == 0xD3: self.c = 1; self.pc += 1
        elif op == 0xE4: self.a = 0; self.pc += 1
        elif op == 0xF4: self.a ^= 0xFF; self.pc += 1
        elif op == 0x90: self.dptr = n1 << 8 | self.code(pc + 2); self.pc += 3
        elif op == 0xA3: self.dptr = (self.dptr + 1) & 0xFFFF; self.pc += 1
        elif op == 0xE0: self.a = self.xr(self.dptr); self.pc += 1
        elif op == 0xF0: self.xw(self.dptr, self.a); self.pc += 1
        elif op == 0xC0: self.push(self.dget(n1)); self.pc += 2
        elif op == 0xD0: self.dset(n1, self.pop()); self.pc += 2
        elif op == 0xE5: self.a = self.dget(n1); self.pc += 2
        elif op == 0xF5: self.dset(n1, self.a); self.pc += 2
        elif 0xA8 <= op <= 0xAF: self.setr(op - 0xA8, self.dget(n1)); self.pc += 2
        elif 0x88 <= op <= 0x8F: self.dset(n1, self.r(op - 0x88)); self.pc += 2
        elif op == 0x75: self.dset(n1, self.code(pc + 2)); self.pc += 3
        elif op == 0xC5: t = self.dget(n1); self.dset(n1, self.a); self.a = t; self.pc += 2
        elif op == 0xB4:
            self.pc += 3; self.c = self.a < n1
            if self.a != n1: self.pc += self.rel(pc + 2)
        elif 0xB8 <= op <= 0xBF:
            v = self.r(op - 0xB8); self.pc += 3; self.c = v < n1
            if v != n1: self.pc += self.rel(pc + 2)
        elif op == 0xB5:
            v = self.dget(n1); self.pc += 3; self.c = self.a < v
            if self.a != v: self.pc += self.rel(pc + 2)
        else:
            raise NotImplementedError(f'opcode {op:02X} at {self.bank:X}:{pc:04X}')

    def run(self, entry, stop_at):
        self.pc = entry
        self.push(0xEE); self.push(0xEE)   # fake return address
        while True:
            if self.pc in stop_at:
                return self.pc
            if self.pc == 0xEEEE: return 'returned'
            self.step()
