"""Known-plaintext search for OSD strings stored as font indices.
Finds windows whose byte-equality pattern matches the text's character-equality pattern
(same char <-> same byte), then checks which candidate mappings agree across strings."""
import sys, collections

FW = sys.argv[1]
data = open(FW, 'rb').read()

TEXTS = [
    "Hot Key Assignment", "Ultra-Low Latency", "Refresh Rate Num", "Quick Start Mode",
    "HDMI Black Level", "Super Sharpness", "Max Brightness", "Reset All Settings",
    "USB Port Select", "Power-off", "Auto Source", "Over Clock", "Over Drive",
    "Black Boost", "Blue Light", "Color Temp.", "Brightness", "Information", "Transparency",
    "AdaptiveSync", "OSD Timeout", "Series Number", "H/V Frequency", "Main Source",
]


def matches(text, width=1, maxhits=50):
    L = len(text)
    first = {}
    eq_pairs = []          # (i, j) with text[i]==text[j], j = first occurrence
    for i, c in enumerate(text):
        if c in first:
            eq_pairs.append((i, first[c]))
        else:
            first[c] = i
    uniq = list(first.values())
    hits = []
    n = len(data) // width
    get = (lambda p: data[p]) if width == 1 else (lambda p: data[p] | data[p + 1] << 8)
    for s in range(0, len(data) - L * width, width):
        ok = True
        for i, j in eq_pairs:
            if get(s + i * width) != get(s + j * width):
                ok = False; break
        if not ok:
            continue
        vals = [get(s + u * width) for u in uniq]
        if len(set(vals)) != len(vals):
            continue
        if len(set(get(s + k * width) for k in range(L))) < 3:
            continue
        hits.append(s)
        if len(hits) > maxhits:
            break
    return hits


def mapping(text, s, width=1):
    get = (lambda p: data[p]) if width == 1 else (lambda p: data[p] | data[p + 1] << 8)
    return {c: get(s + i * width) for i, c in enumerate(text)}


if __name__ == '__main__':
    width = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    # Only strings with repeated chars give a useful filter
    results = {}
    for t in TEXTS:
        h = matches(t, width)
        results[t] = h
        print(f"{t!r:24} hits={len(h) if len(h) <= 50 else '>50'}", ' '.join(f'{x:06X}' for x in h[:8]))
    # Consistency: find mapping char->byte agreed by many (text,hit) pairs
    votes = collections.Counter()
    for t, hs in results.items():
        if 0 < len(hs) <= 50:
            for s in hs:
                for c, v in mapping(t, s, width).items():
                    votes[(c, v)] += 1
    print("\nTop char->code votes:")
    for (c, v), n in votes.most_common(60):
        print(f"  {c!r} -> 0x{v:02X}  ({n})")
