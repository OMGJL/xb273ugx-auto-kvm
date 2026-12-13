"""Build the auto-KVM firmware image: every input remembers its own USB Port Select.
Usage:
  python mkpatch.py BASE.bin OUT.bin        BASE = your own full 4 MiB dump, or firmware/stock_code.bin (960 KiB)
  python mkpatch.py --patch-file OUT.txt    write the patch as a human-readable list of bytes
The code area (first 0xF0000 bytes) of BASE must be the known stock firmware 0.08 (SHA256 checked).
OUT has the same size as BASE; only bytes inside the code area change.

Storage: settings EEPROM (I2C 0xA0, accessed by the firmware's own 0:005E write / 0:DB3B read)
  0x1F0 + input (input = CE75: 0 HDMI1, 1 HDMI2, 2 DP, 3 DP ALT) holds 0xA0 | usb (usb 0 = B-Type, 1 = C-Type).
  Any other value = never set -> default (DP ALT -> C-Type, others -> B-Type).
  0x1F0-0x1FF is unused by the firmware (highest block is 0x19D + 6*13 .. 0x1EF).

Hook 1, bank 9, OSD "USB Port Select" changed (9:BF01, was LJMP 25AE->E:A18B apply USB):
  LJMP 9:FF00: apply USB as before, then EEPROM[0x1F0+CE75] = 0xA0|CEBD. Return A18B's carry.
Hook 2, bank 8, SetInput (8:FE84, was LJMP 2A16->E:D634 switch input):
  LJMP 8:FF00: CEBD = EEPROM slot of the new input (or default); if it changed, QueueAdd(100 ms, cmd 0x12)
  (cmd 0x12 = firmware's own USB apply with retry, D:B809). Then continue with the original switch.
Hook 3 (hotkey, optional, see HOTKEY_* below), bank 9, OSD main loop 9:7F75:
  9:7F75 (was LCALL 265C -> 0:FDE6 get mode, first instruction of the loop) -> LJMP 9:FF30
  Key code 7 (function key nearest the joystick, D221; the key scanner resets it to 0Ah every loop),
  no PBP (CEC3 = 0), OSD closed (D21E:D21F = 0), mode 2 (display setting / searching for a signal)
  or 3 (active): switch input with the call sequence the OSD input list uses on OK, mark the key as
  used (D221 = 0Ah), then continue the loop. Otherwise the loop runs exactly as before.
  Hooking the loop entry (not the key handler) also catches presses during the first seconds after a
  switch, when the loop skips the OSD key handler.
"""
import sys, hashlib

# ---------------------------------------------------------------------------------------------
# One-key KVM hotkey. With the OSD closed, the function key nearest the joystick (key code 7,
# normally "open quick menu") switches straight between two inputs. Other keys are unchanged.
# Input numbers: 0 = HDMI1, 1 = HDMI2, 2 = DP, 3 = DP ALT (USB-C).
# Rule: if the current input is HOTKEY_A, go to HOTKEY_B; from any other input, go to HOTKEY_A.
# The USB hub port still follows the per-input memory below (set it once in the OSD per input).
# Set HOTKEY_ENABLED = False to build the image without the hotkey.
HOTKEY_ENABLED = True
HOTKEY_A = 2
HOTKEY_B = 3
# ---------------------------------------------------------------------------------------------

S9 = bytes([
    0x12, 0x25, 0xAE,       # FF00 LCALL 25AE        (-> E:A18B: apply USB, as the original tail jump did)
    0xC0, 0xD0,             # FF03 PUSH PSW          (keep its carry result for our caller)
    0x90, 0xCE, 0xBD,       # FF05 MOV DPTR,#CEBDh
    0xE0,                   # FF08 MOVX A,@DPTR
    0x44, 0xA0,             # FF09 ORL A,#A0h
    0xF0,                   # FF0B MOVX @DPTR,A      (encode in place: 0xA0|usb)
    0x90, 0xCE, 0x75,       # FF0C MOV DPTR,#CE75h
    0xE0,                   # FF0F MOVX A,@DPTR
    0x54, 0x03,             # FF10 ANL A,#03h
    0x24, 0xF0,             # FF12 ADD A,#F0h
    0xFF,                   # FF14 MOV R7,A          (EEPROM addr low)
    0x7E, 0x01,             # FF15 MOV R6,#01h       (EEPROM addr high -> 0x1F0+input)
    0x7B, 0x01,             # FF17 MOV R3,#01h       (generic ptr: xdata)
    0x7A, 0xCE,             # FF19 MOV R2,#CEh
    0x79, 0xBD,             # FF1B MOV R1,#BDh       (-> CEBD)
    0x7C, 0x00,             # FF1D MOV R4,#00h
    0x7D, 0x01,             # FF1F MOV R5,#01h       (length 1)
    0x12, 0x00, 0x5E,       # FF21 LCALL 005E        (EEPROM write)
    0x90, 0xCE, 0xBD,       # FF24 MOV DPTR,#CEBDh
    0xE0,                   # FF27 MOVX A,@DPTR
    0x54, 0x01,             # FF28 ANL A,#01h
    0xF0,                   # FF2A MOVX @DPTR,A      (decode back)
    0xD0, 0xD0,             # FF2B POP PSW
    0x22,                   # FF2D RET
])

S8 = bytes([
    0xC0, 0x07,             # FF00 PUSH 07h          (R7 = display mode from 3:F6A4, arg 1 of E:D634)
    0xC0, 0x05,             # FF02 PUSH 05h          (R5 = port id, arg 2 of E:D634)
    0x90, 0xCE, 0xBD,       # FF04 MOV DPTR,#CEBDh
    0xE0,                   # FF07 MOVX A,@DPTR
    0xC0, 0xE0,             # FF08 PUSH ACC          (old USB value)
    0x90, 0xCE, 0x75,       # FF0A MOV DPTR,#CE75h   (new input, just stored by SetInput)
    0xE0,                   # FF0D MOVX A,@DPTR
    0x54, 0x03,             # FF0E ANL A,#03h
    0x24, 0xF0,             # FF10 ADD A,#F0h
    0xFF,                   # FF12 MOV R7,A
    0x7E, 0x01,             # FF13 MOV R6,#01h       (EEPROM 0x1F0+input)
    0x7B, 0x01,             # FF15 MOV R3,#01h
    0x7A, 0xCE,             # FF17 MOV R2,#CEh
    0x79, 0xBD,             # FF19 MOV R1,#BDh       (read into CEBD)
    0x7C, 0x00,             # FF1B MOV R4,#00h
    0x7D, 0x01,             # FF1D MOV R5,#01h
    0x12, 0x27, 0x1C,       # FF1F LCALL 271C        (-> 0:DB3B EEPROM read)
    0x90, 0xCE, 0xBD,       # FF22 MOV DPTR,#CEBDh
    0xE0,                   # FF25 MOVX A,@DPTR
    0x64, 0xA0,             # FF26 XRL A,#A0h
    0xFF,                   # FF28 MOV R7,A
    0x54, 0xFE,             # FF29 ANL A,#FEh
    0x60, 0x0B,             # FF2B JZ FF38           (valid slot: R7 = 0/1)
    0x90, 0xCE, 0x75,       # FF2D MOV DPTR,#CE75h   (never set: default)
    0xE0,                   # FF30 MOVX A,@DPTR
    0x7F, 0x00,             # FF31 MOV R7,#00h
    0xB4, 0x03, 0x02,       # FF33 CJNE A,#03h,FF38
    0x7F, 0x01,             # FF36 MOV R7,#01h
    0x90, 0xCE, 0xBD,       # FF38 MOV DPTR,#CEBDh
    0xEF,                   # FF3B MOV A,R7
    0xF0,                   # FF3C MOVX @DPTR,A      (CEBD = remembered/default value)
    0xD0, 0xE0,             # FF3D POP ACC
    0x6F,                   # FF3F XRL A,R7
    0x60, 0x09,             # FF40 JZ FF4B           (unchanged: nothing to apply)
    0x7D, 0x12,             # FF42 MOV R5,#12h
    0x7F, 0x64,             # FF44 MOV R7,#64h
    0x7E, 0x00,             # FF46 MOV R6,#00h
    0x12, 0x0B, 0x6E,       # FF48 LCALL 0B6E        (-> 3:C3AF QueueAdd(100 ms, cmd 0x12))
    0xD0, 0x05,             # FF4B POP 05h
    0xD0, 0x07,             # FF4D POP 07h
    0x02, 0x2A, 0x16,       # FF4F LJMP 2A16         (-> E:D634, original input switch)
])


def hotkey_stub(a, b):
    """Bank 9 code at 9:FF30, entered from 9:7F75 (start of the OSD main loop)."""
    assert a in range(4) and b in range(4) and a != b
    code = bytes([
        0x90, 0xD2, 0x21,   # FF30 MOV DPTR,#D221h   (key code of this loop, 0Ah = none)
        0xE0,               # FF33 MOVX A,@DPTR
        0xB4, 0x07, 0x1D,   # FF34 CJNE A,#07h,FF54  (not our key: original)
        0x90, 0xCE, 0xC3,   # FF37 MOV DPTR,#CEC3h   (PBP/PIP layout, 0 = single picture)
        0xE0,               # FF3A MOVX A,@DPTR
        0x70, 0x17,         # FF3B JNZ FF54
        0x90, 0xD2, 0x1E,   # FF3D MOV DPTR,#D21Eh   (OSD state, 0:0 = no menu open)
        0xE0,               # FF40 MOVX A,@DPTR
        0x70, 0x11,         # FF41 JNZ FF54
        0xA3,               # FF43 INC DPTR
        0xE0,               # FF44 MOVX A,@DPTR
        0x70, 0x0D,         # FF45 JNZ FF54
        0x12, 0x26, 0x5C,   # FF47 LCALL 265C        (-> 0:FDE6: R7 = mode)
        0xEF,               # FF4A MOV A,R7
        0x64, 0x03,         # FF4B XRL A,#03h
        0x60, 0x0B,         # FF4D JZ FF5A           (mode 3: active)
        0xEF,               # FF4F MOV A,R7
        0x64, 0x02,         # FF50 XRL A,#02h
        0x60, 0x06,         # FF52 JZ FF5A           (mode 2: display setting / searching)
        0x12, 0x26, 0x5C,   # FF54 LCALL 265C        (original first instruction of 9:7F75)
        0x02, 0x7F, 0x78,   # FF57 LJMP 7F78         (continue the original loop)
        0x12, 0xFF, 0x65,   # FF5A LCALL FF65        (switch)
        0x90, 0xD2, 0x21,   # FF5D MOV DPTR,#D221h
        0x74, 0x0A,         # FF60 MOV A,#0Ah
        0xF0,               # FF62 MOVX @DPTR,A      (key used up)
        0x80, 0xEF,         # FF63 SJMP FF54
        0x90, 0xCE, 0x75,   # FF65 MOV DPTR,#CE75h   (current input)
        0xE0,               # FF68 MOVX A,@DPTR
        0xB4, a, 0x04,      # FF69 CJNE A,#A,FF70
        0x7F, b,            # FF6C MOV R7,#B         (on A: go to B)
        0x80, 0x02,         # FF6E SJMP FF72
        0x7F, a,            # FF70 MOV R7,#A         (anywhere else: go to A)
        0x90, 0xD2, 0x0D,   # FF72 MOV DPTR,#D20Dh   (D20D:D20E = selection, as the input list has it)
        0xE4,               # FF75 CLR A
        0xF0,               # FF76 MOVX @DPTR,A
        0xA3,               # FF77 INC DPTR
        0xEF,               # FF78 MOV A,R7
        0xF0,               # FF79 MOVX @DPTR,A
        0x12, 0x79, 0x8A,   # FF7A LCALL 798A        (C9C3 = 0; R3 = R5 = 0; R7 = 0Fh)
        0x12, 0x25, 0x12,   # FF7D LCALL 2512        (-> 0:FC3D)
        0x7F, 0x20,         # FF80 MOV R7,#20h
        0x12, 0x26, 0x62,   # FF82 LCALL 2662        (-> 0:FE4B)
        0x12, 0x23, 0xDA,   # FF85 LCALL 23DA        (-> 3:F6A4)
        0x12, 0x25, 0xB4,   # FF88 LCALL 25B4        (-> 0:FE1F)
        0xD2, 0x00,         # FF8B SETB 20h.0
        0x12, 0x25, 0x8A,   # FF8D LCALL 258A        (-> 0:FD75)
        0x12, 0x25, 0x06,   # FF90 LCALL 2506        (-> 8:FABB close OSD)
        0x12, 0x78, 0x1D,   # FF93 LCALL 781D        (R7 = A = D20E)
        0x90, 0xCE, 0x75,   # FF96 MOV DPTR,#CE75h
        0xF0,               # FF99 MOVX @DPTR,A      (CE75 = new input)
        0x12, 0x27, 0x76,   # FF9A LCALL 2776        (-> 8:FE6A SetInput(R7), auto-KVM hook included)
        0x02, 0x78, 0xC8,   # FF9D LJMP 78C8         (D232 &= 7Fh; D220 = 12h; RET)
    ])
    assert len(code) == 0x70 and code[0x2B:0x2D] == bytes([0xFF, 0x65])
    return code


S9K = hotkey_stub(HOTKEY_A, HOTKEY_B)

# (file offset, expected old bytes, new bytes)
PATCHES = [
    (0x9FF00, b'\xFF' * len(S9), S9),
    (0x8FF00, b'\xFF' * len(S8), S8),
    (0x9BF01, bytes([0x02, 0x25, 0xAE]), bytes([0x02, 0xFF, 0x00])),
    (0x8FE84, bytes([0x02, 0x2A, 0x16]), bytes([0x02, 0xFF, 0x00])),
]
if HOTKEY_ENABLED:
    PATCHES += [
        (0x9FF30, b'\xFF' * len(S9K), S9K),
        (0x97F75, bytes([0x12, 0x26, 0x5C]), bytes([0x02, 0xFF, 0x30])),
    ]
TRAMPS = {0x0B6E: '90c3af020898', 0x2A16: '90d634020969', 0x25AE: '90a18b020969', 0x271C: '90db3b' }


def build(base):
    img = bytearray(base)
    for b in range(15):
        o = b * 0x10000
        for a, h in TRAMPS.items():
            assert img[o + a:o + a + len(h) // 2] == bytes.fromhex(h), f'trampoline {a:04X} bank {b}'
    assert set(img[0x8FEFB:0x90000]) == {0xFF} and set(img[0x9FED4:0xA0000]) == {0xFF}
    for off, old, new in PATCHES:
        assert img[off:off + len(old)] == old, f'unexpected bytes at {off:X}'
        img[off:off + len(new)] = new
    return img


CODE = 0xF0000
KNOWN_BASE = {
    '8EBB186E65015FF9054F4E4537C668D2FE4220041CE87BF3D0915E050F28A818': 'stock firmware 0.08 (2021-08-06)',
    'AC972D42D6B9FEC8D21DA2E6C6EE4D31266BC9E443427243B7CC2F8CD7D7B7EF': 'stock 0.08 + "Informat10n" test string',
}


def code_sha(b):
    return hashlib.sha256(bytes(b[:CODE])).hexdigest().upper()


def patch_text():
    lines = ['# auto-KVM patch for Acer XB273U GX firmware 0.08 (code area SHA256 8EBB186E...F28A818)',
             '# offset = byte offset in the SPI flash (= bank*0x10000 + address); old = stock bytes; new = patched bytes',
             '# flash sectors touched (4 KiB each): 0x08F000, 0x09B000, 0x09F000' + (', 0x097000' if HOTKEY_ENABLED else ''),
             f'# hotkey: {"on, inputs " + str(HOTKEY_A) + " <-> " + str(HOTKEY_B) if HOTKEY_ENABLED else "off"}'
             ' (0 HDMI1, 1 HDMI2, 2 DP, 3 DP ALT)']
    for off, old, new in PATCHES:
        lines.append(f'offset 0x{off:06X}  len {len(new):3d}')
        lines.append('  old ' + old.hex(' ').upper())
        lines.append('  new ' + new.hex(' ').upper())
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    if sys.argv[1] == '--patch-file':
        open(sys.argv[2], 'w', encoding='utf-8').write(patch_text()); print('written', sys.argv[2]); sys.exit()
    base = open(sys.argv[1], 'rb').read()
    if len(base) not in (CODE, 0x400000):
        sys.exit(f'BASE must be 4194304 bytes (full dump) or {CODE} bytes (code area); got {len(base)}')
    h = code_sha(base)
    if h not in KNOWN_BASE:
        sys.exit(f'Code area SHA256 {h} is not the known stock firmware. Your monitor may have a different firmware '
                 'revision. STOP: do not flash anything.')
    print('BASE code area:', KNOWN_BASE[h])
    img = build(base)
    diff = [i for i in range(len(img)) if img[i] != base[i]]
    secs = sorted({i & ~0xFFF for i in diff})
    print(f'{len(diff)} bytes changed, sectors: {[hex(s) for s in secs]}')
    open(sys.argv[2], 'wb').write(img)
    out_sha = code_sha(img)
    print('OUT code area SHA256', out_sha)
    desc = f'hotkey {HOTKEY_A}<->{HOTKEY_B}' if HOTKEY_ENABLED else 'no hotkey'
    print('Line for $KnownCode in tools/nvisp.ps1 (needed only if this SHA256 is not listed there yet):')
    print(f"    '{out_sha}' = 'my build: {KNOWN_BASE[h]} + auto-KVM patch + {desc}'")
