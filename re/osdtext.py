"""Decode OSD font-index text. Usage: osdtext.py FW START LEN  |  osdtext.py FW find TEXT"""
import sys
data = open(sys.argv[1], 'rb').read()

DEC = {}
for i in range(26):
    DEC[0x19 + i] = chr(ord('A') + i)
    DEC[0x35 + i] = chr(ord('a') + i)


def dec(b):
    return DEC.get(b, None)


def show(start, length):
    for row in range(start, start + length, 32):
        chunk = data[row:row + 32]
        hx = ' '.join(f'{x:02X}' for x in chunk)
        tx = ''.join(dec(x) or '.' for x in chunk)
        print(f'{row:06X}  {hx}  {tx}')


ENC = {v: k for k, v in DEC.items()}


def find(text):
    # letters only; other chars are wildcards
    L = len(text)
    out = []
    for s in range(len(data) - L):
        ok = True
        for i, c in enumerate(text):
            if c in ENC and data[s + i] != ENC[c]:
                ok = False; break
        if ok:
            out.append(s)
    return out


if __name__ == '__main__':
    if sys.argv[2] == 'find':
        for t in sys.argv[3:]:
            hits = find(t)
            print(f'{t!r}: ' + ' '.join(f'{h:06X}' for h in hits[:20]) + (' ...' if len(hits) > 20 else ''))
            for h in hits[:3]:
                print('   ', ' '.join(f'{x:02X}' for x in data[h - 4:h + len(t) + 4]))
    else:
        show(int(sys.argv[2], 16), int(sys.argv[3], 16))
