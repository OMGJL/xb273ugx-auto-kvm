"""Build string-ID -> text map from GetString (bank2:DA1A) jump table at bank2:DA48 (0x97 entries)."""
import sys
d = open(sys.argv[1], 'rb').read()
DEC = {}
for i in range(26):
    DEC[0x19 + i] = chr(65 + i); DEC[0x35 + i] = chr(97 + i)
DEC[0x02] = ' '; DEC[0x08] = '-'; DEC[0x09] = '.'
for i in range(10):
    DEC[0x0F + i] = str(i)   # guess, verified loosely


def txt(p, n=30):
    o = ''
    for b in d[p:p + n]:
        if b == 0xFF:
            break
        o += DEC.get(b, '·')
    return o


B = 0x20000
res = {}
for i in range(0x97):
    e = B + 0xDA48 + 3 * i
    assert d[e] == 0x02
    tgt = B + (d[e + 1] << 8 | d[e + 2])
    c = d[tgt:tgt + 16]
    desc = '?'
    if c[0:3] == b'\x12\xf1\x8e' and c[3] == 0x74 and c[7] == 0x74:
        a = c[4] << 8 | c[8]
        desc = f'str {a:04X} "{txt(B + a)}"'
    elif c[0:3] == b'\x12\xf1\xc0' and c[3] == 0x24 and c[8] == 0x34:
        a = (c[9] << 8 | c[4])
        idx = (a - 0xD6D3) // 3
        p = d[B + a + 1] << 8 | d[B + a + 2]
        desc = f'valtbl[{idx}+v] first="{txt(B + p)}"'
    elif tgt == B + 0xE325:
        desc = '(none)'
    else:
        desc = 'code ' + c[:10].hex()
    res[i] = desc
    print(f'{i:02X}  {tgt & 0xFFFF:04X}  {desc}')
