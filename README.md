**English** | [中文](README.zh-CN.md)

# xb273ugx-auto-kvm: make the USB hub follow the input on the Acer Predator XB273U GX

The Acer Predator XB273U GX has a built-in USB hub. In the on-screen menu (OSD) you can choose by hand whether the hub
connects to the computer on the USB-B cable or to the computer on the USB-C cable. But the monitor never switches it by
itself. Every time you switch the picture from DisplayPort to USB-C (DP Alt mode), you have to open the on-screen menu
and change "USB Port Select" by hand, every single time. Acer's "Modes" do not save the input or the USB choice either.
The hardware for a KVM is right there, but the firmware simply does not use it, which is a real pity.

This project patches the monitor's own firmware so that **every input remembers its own USB Port Select setting**:

- When you switch to an input, the monitor automatically moves the USB hub to the side you last chose for that input.
- To choose, just switch to the input and change "USB Port Select" in the on-screen menu once, the normal way.
  The monitor remembers it, also after you unplug the power.
- An input you have never set uses a sensible default: **DP ALT (USB-C) uses C-Type, every other input uses B-Type.**
  So with no setup at all, switching to USB-C takes the keyboard and mouse to the USB-C computer, and switching back
  to DP or HDMI takes them back to the USB-B computer.

It also adds a **one-key input switch**:

- When no on-screen menu is open, press the **function key closest to the joystick** (the third of the three small keys
  under the power key). The monitor switches straight from DisplayPort to USB-C (DP ALT), or from USB-C back to
  DisplayPort. From HDMI it goes to DisplayPort. The USB hub follows the input as described above, so one key press
  moves the screen, keyboard and mouse to the other computer.
- Without the patch, this key only opens the small quick menu, and switching the input takes five presses.
- When a menu is open, the key does exactly what it did before. All other keys are unchanged.
- Which two inputs the key switches between is easy to change. See
  [Changing which inputs the hotkey switches](#changing-which-inputs-the-hotkey-switches).

Nothing has to run on your computer after the patch is installed. The monitor does it all by itself.

The patch is installed through the normal video cable from a Windows PC with an NVIDIA graphics card. You do not need to
open the monitor and you do not need any extra hardware.

---

## Disclaimer

- Almost all of the text in this README was written by Claude Opus 5.5 (Medium). I only made a few small edits.
- **This patch has only been tested on my own monitor, and only that one.**
  I do not know whether Acer made several hardware or firmware revisions of the XB273U GX. Another revision may use
  different firmware. The scripts check the firmware very carefully and refuse to write anything if it is not
  byte-for-byte the firmware described here. But flashing firmware can still brick the monitor. You do it at your own
  risk, and I am not responsible for what happens.
- Flashing firmware always carries a risk. If the power goes out or the display cable disconnects while the flash is
  being written, the monitor may be bricked, so be very, very careful.
  Then the only way back is to open the monitor and rewrite the flash chip with an SPI programmer (for example a CH341A
  with a SOIC-8 clip). So at the very least, make sure you dump and back up your own firmware first.
- This project is not affiliated with Acer or Realtek.

---

## The exact monitor this was tested on

| Item | Value |
|---|---|
| Monitor | Acer Predator XB273U GX (27", 2560x1440, 240 Hz) |
| EDID manufacturer and product code | `ACR` / `0x0831` (EDID bytes 8 to 11 are `04 72 31 08`) |
| EDID manufacture date | week 48 of 2021 |
| Firmware (text inside the firmware) | `Model:XB273UGX  Chips:RTD2718Q  Date:20210806  Version:0.08` |
| Firmware code area SHA256 (flash `0x000000` to `0x0EFFFF`) | `8EBB186E65015FF9054F4E4537C668D2FE4220041CE87BF3D0915E050F28A818` |
| Scaler (main chip) | Realtek RTD2718Q (an 8051 microcontroller inside) |
| Panel | AU Optronics M270DAN08.0 |
| SPI flash chip | Macronix, JEDEC ID `C2 20 16` (4 MiB) |
| Settings EEPROM | separate I2C EEPROM at address `0xA0` |
| USB hub chip | Realtek RTS5411 (Windows shows `USB\VID_0BDA&PID_5411` and `USB\VID_0BDA&PID_0411`) |
| Computer used | Windows 11, NVIDIA GeForce RTX 4070, DisplayPort cable plus an HDMI cable, normal user account (no administrator needed) |

The scripts identify your firmware by its checksum. You do not need to look up anything by hand.

---

## What you need

1. **The same monitor**, an Acer Predator XB273U GX.
2. **A Windows 10 or Windows 11 PC with an NVIDIA graphics card.** The scripts talk to the monitor through NVIDIA's
   driver (NVAPI). AMD and Intel graphics will not work with these scripts.
3. **A DisplayPort cable from the NVIDIA card straight to the monitor.** No adapters, no docks, no KVM switches in between.
4. **Recommended: an HDMI cable from the same NVIDIA card to the monitor as well.** It is a second path to the monitor's
   programming interface. If the DisplayPort path ever has a problem, you can use HDMI instead.
5. **PowerShell 7** (the command is `pwsh`). Windows comes with the old "Windows PowerShell 5.1", which is a different
   program. Install PowerShell 7 from the Microsoft Store or with `winget install Microsoft.PowerShell`.
   Use `pwsh` for every command in this guide, not `powershell`.
6. **Python 3.8 or newer.** You only need it for the optional checks (steps 4 and 5), not for flashing.
7. **Optional, for the worst case only:** an SPI flash programmer such as a CH341A with a SOIC-8 clip. You only need this
   if the monitor stops working completely and you have to rewrite the flash chip directly.

---

## Files in this repository

| File | What it is |
|---|---|
| `tools/nvisp.ps1` | The main tool. It finds the monitor, reads information from it, and writes firmware sectors. It has many safety checks built in (see the comment at the top of the file). |
| `tools/nvi2c.ps1` | A read-only tool that makes a full 4 MiB backup of your monitor's flash chip. |
| `firmware/stock_code.bin` | The original Acer firmware 0.08, code area only (`0x000000` to `0x0EFFFF`, 983040 bytes). |
| `firmware/autokvm_code.bin` | The same code area with the auto-KVM patch and the one-key input switch (DP <-> DP ALT) applied. This is what gets written to the monitor. |
| `firmware/autokvm_nohotkey_code.bin` | The older version of the patch: auto-KVM only, without the one-key input switch. You need it only if you installed that older version before, or if you do not want the hotkey. |
| `firmware/autokvm_patch.txt` | The patch as plain text: every changed byte with its address, the old value and the new value. |
| `firmware/SHA256SUMS.txt` | SHA256 checksums of the three `.bin` files. |
| `patch/mkpatch.py` | Builds `autokvm_code.bin` from the original firmware, so you can check that the file is really just the original plus the patch. The hotkey's two inputs are set at the top of this file. |
| `patch/emu8051.py`, `patch/test_autokvm.py`, `patch/test_hotkey.py` | A small 8051 emulator and two tests that run the patched firmware code in the emulator and compare it with the original firmware. |
| `re/` | The reverse-engineering tools (disassembler, cross-reference finder and so on) and my notes in Chinese (`re/NOTES.zh-CN.md`). You do not need them to install the patch. |

**Why the repository does not contain a full 4 MiB firmware image:** the last part of the flash chip holds data that is
unique to each monitor: what looks like the HDCP keys (licensed secrets used for copy protection) and the serial number in the stored EDID. Publishing
those would be illegal and would also identify my monitor. The code area (`0x000000` to `0x0EFFFF`) does not contain any
of that, and the patch only changes the code area. **For the same reason, never upload your own full backup anywhere.**

---

## Step-by-step installation

Do the steps in order. Do not skip the checks. If any step prints something different from what is described here,
stop and do not continue.

### Step 0: download the repository and open PowerShell 7 in it

Download the repository (the green "Code" button on GitHub, then "Download ZIP", and unzip it), or clone it with git.
Open PowerShell 7 and go to the folder, for example:

```powershell
cd C:\path\to\xb273ugx-auto-kvm
```

All commands below are run from this folder. Each command starts with `pwsh -NoProfile -ExecutionPolicy Bypass -File`,
which runs the script in a clean PowerShell 7 even if Windows normally blocks downloaded scripts.

Close any software that talks to monitors over DDC/CI while you do this, for example monitor control apps or
brightness tools, so that they do not interfere.

### Step 1: find the monitor (read-only, safe)

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 list
```

This only reads the monitor's EDID. On my computer, with both DisplayPort and HDMI connected, it printed:

```
GPU0: connectedOutputs=0x00000300 displayIds=[0x80061083, 0x80061082]
  mask 0x00000100: EDID[8..11]=04 72 31 08 <== Acer XB273U GX
  mask 0x00000200: EDID[8..11]=04 72 31 08 <== Acer XB273U GX
```

Every line that ends with `<== Acer XB273U GX` is one cable to the monitor. The `mask` value on that line is what you
pass as `-Mask` in the next steps. On my computer `0x00000200` was DisplayPort and `0x00000100` was HDMI. Your numbers can
be different. To find out which mask is which cable, unplug one cable, run `list` again, and see which line disappears.

Write down the DisplayPort mask. In the commands below I write it as `0x200`; replace it with your own value.

If no line says `Acer XB273U GX`, stop. The monitor is not connected to an NVIDIA card, or it is a different model.

### Step 2: check that the programming interface answers (read-only, safe)

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 probe -Mask 0x200
```

Expected output:

```
  dev 0xA0: ACK  ...
  dev 0x6E: ACK  ...
  dev 0x94: ACK  00 00 00 00
  dev 0x22: no ack (-1)  00 00 00 00
```

The important line is `dev 0x94: ACK`. Address `0x94` is the scaler's programming interface (Realtek calls it ISP,
in-system programming). If it says `no ack`, stop.

If you connected HDMI too, run the same command with the HDMI mask. It should also say `dev 0x94: ACK`.
Then you know that HDMI works as a backup path.

### Step 3: make a full backup of your own monitor (strongly recommended)

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvi2c.ps1 dump -IUnderstand -Mask 0x200
```

What happens:

- The script puts the scaler into programming mode. **The picture freezes and the monitor stops reacting to its buttons.
  This is normal.** Your computer keeps running. Use another screen or wait.
- It reads the whole 4 MiB flash chip twice. Each pass takes about 5 and a half minutes, so about 11 minutes in total.
- It saves `tools\xb273ugx_flash_pass1.bin` and `tools\xb273ugx_flash_pass2.bin` and checks that both are identical.
  The last lines must say `Both passes IDENTICAL.`
- Then **unplug the monitor's power cord, wait 5 seconds, and plug it back in.** That is the only way to leave
  programming mode. The monitor starts normally again.

Copy the two backup files somewhere safe, for example a USB stick. This backup is your monitor's complete original
flash, including its own HDCP keys, so it is the only thing that can fully restore this exact monitor with an SPI
programmer. **Keep it private. Never upload it.**

### Step 4: check that your firmware is the one this patch was made for (safe)

If you made the backup in step 3, run:

```powershell
python .\patch\mkpatch.py .\tools\xb273ugx_flash_pass1.bin .\tools\my_autokvm_full.bin
```

It must print `BASE code area: stock firmware 0.08 (2021-08-06)` and
`OUT code area SHA256 CD89A034A4E5076E17B4237E63194444F55B98C17B2DC0239F3FE23DC7C6F37E`.
If it prints `is not the known stock firmware`, **stop. Your monitor has a different firmware, and this patch must not
be written to it.**
(The output file `my_autokvm_full.bin` is not needed for anything. It contains your HDCP keys, so delete it.)

If you skipped step 3, you can check the firmware directly on the monitor instead. This also freezes the picture until you
unplug the power:

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 info -Mask 0x200 -IUnderstand
```

Expected output:

```
ISP mode entered.
JEDEC  : C22016
Status : 0xFC  (SRWD=1 QE=1 BP3..0=15 WEL=0 WIP=0)
Config : 0x00
Computing the hardware CRC of the code area 0x000000-0x0EFFFF (a few seconds)...
Code area HW CRC-8 = 0x7E  ->  stock firmware 0.08 (2021-08-06)
```

The JEDEC line must be `C22016` and the last line must say `stock firmware 0.08`. If it says `UNKNOWN`, stop.
If it says `stock 0.08 + auto-KVM patch` (CRC `0x7E` is the original, `0x95` is the older patch without the hotkey),
you already installed the older version: skip step 6 and follow
[Upgrading from the older version without the hotkey](#upgrading-from-the-older-version-without-the-hotkey) instead.
Then unplug the power cord, wait 5 seconds, and plug it back in.

This check uses an 8-bit checksum, so it is a weaker check than step 4 with a full backup. The flash step below checks
again, byte by byte, that the four sectors it will change hold exactly the original data before it erases anything.

### Step 5: optional, run the emulator test (safe, does not touch the monitor)

```powershell
python .\patch\test_autokvm.py .\firmware\stock_code.bin .\firmware\autokvm_code.bin
```

It runs the patched code in a small 8051 emulator through a typical day of switching inputs and changing the USB setting,
and it must end with `ALL PASS`. Then test the hotkey:

```powershell
python .\patch\test_hotkey.py .\firmware\stock_code.bin .\firmware\autokvm_code.bin
```

It presses every key in every situation (menu open or closed, every input, every monitor state) on both the original
and the patched firmware. For the hotkey it checks that the patched firmware makes exactly the same calls as the
original menu does when you choose the input by hand and press OK; for everything else it checks that nothing changed.
It must end with `ALL PASS`.

You can also check that `autokvm_code.bin` is exactly the original firmware plus the patch:

```powershell
python .\patch\mkpatch.py .\firmware\stock_code.bin .\tools\check.bin
```

This must print `OUT code area SHA256 CD89A034...F37E`, the same checksum as `firmware\autokvm_code.bin` in
`firmware\SHA256SUMS.txt`. You can delete `check.bin` afterwards.

### Step 6: write the patch into the monitor

Before you start:

- The monitor must be working normally. If it is still frozen from an earlier step, unplug the power, wait 5 seconds,
  and plug it back in first.
- Make sure the PC will not go to sleep and the monitor's power cord will not be pulled for the next few minutes.
- Do not touch the monitor's buttons while the script runs.

Run (one line):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 flashsector -Mask 0x200 -Backup .\firmware\stock_code.bin -Image .\firmware\autokvm_code.bin -Sector 0x9F000,0x8F000,0x97000,0x9B000 -IUnderstand
```

What this does:

1. It checks that both files are known images (by SHA256), and that the patched image differs from the original only
   inside the four listed sectors.
2. It puts the scaler into programming mode (the picture freezes), reads the flash chip ID (must be `C22016`) and the
   status register.
3. It reads the four sectors from the monitor and checks that each one is byte-for-byte identical to the original.
   If not, it stops before erasing anything.
4. The flash chip comes from the factory with write protection switched on (status register `0xFC`). The script
   switches it off (`0xC0`) and checks that the change worked.
5. It erases and rewrites the sectors one at a time, in the order given. The order matters: first the sectors with
   the new code (`0x9F000`, then `0x8F000`, which holds both new code and the input switch hook), last the two sectors
   with the hooks that jump into the new code (`0x97000` and `0x9B000`). After each sector it reads the whole
   sector back, compares every byte, and also lets the scaler compute a hardware CRC of it.
6. When everything matches, it switches the write protection back on (`0xFC`).

Expected output:

```
-Backup: stock firmware 0.08 (2021-08-06)
-Image: stock 0.08 + auto-KVM patch + hotkey v3 DP<->DP ALT
ISP mode entered.
JEDEC  : C22016
Status : 0xFC  (SRWD=1 QE=1 BP3..0=15 WEL=0 WIP=0)
Config : 0x00
Sector 0x09F000: equals backup=True equals target=False
Sector 0x08F000: equals backup=True equals target=False
Sector 0x097000: equals backup=True equals target=False
Sector 0x09B000: equals backup=True equals target=False
Clearing block-protect bits (status 0xFC -> 0xC0)...
Status now 0xC0
--- Sector 0x09F000: erasing...
After erase: 0 non-FF bytes
Verify: 0 mismatching bytes; HW CRC 0xA0, expected 0xA0
--- Sector 0x08F000: erasing...
After erase: 0 non-FF bytes
Verify: 0 mismatching bytes; HW CRC 0x62, expected 0x62
--- Sector 0x097000: erasing...
After erase: 0 non-FF bytes
Verify: 0 mismatching bytes; HW CRC 0x54, expected 0x54
--- Sector 0x09B000: erasing...
After erase: 0 non-FF bytes
Verify: 0 mismatching bytes; HW CRC 0xFC, expected 0xFC
Re-protected, status 0xFC
ALL SECTORS WRITTEN AND VERIFIED. Power-cycle the monitor.
```

When you see `ALL SECTORS WRITTEN AND VERIFIED`, unplug the monitor's power cord, wait 5 seconds, and plug it back in.

If you see `VERIFY FAILED` or any error after the erasing started, **do not unplug the monitor**. Read
"If something goes wrong" below.

### Step 7: check that it works

1. The monitor starts normally and the on-screen menu opens normally.
2. Connect a computer with USB-C (DP Alt mode) and switch the input to it. The keyboard and mouse on the monitor's hub
   should move to that computer, and the menu should show "USB Port Select: C-Type".
3. Switch back to DisplayPort. The keyboard and mouse should move back to the USB-B computer ("B-Type").
4. To test the memory: while on DisplayPort, change "USB Port Select" to C-Type in the menu. Switch to another input
   and back to DisplayPort. It should still be C-Type. Unplug the power, plug it back in, switch to another input and
   back again. It should still remember. (Afterwards set it to whatever you actually want.)
5. To test the hotkey: close all menus and press the function key closest to the joystick once. The input should
   switch from DisplayPort to USB-C (or back), and the USB hub should follow. With a menu open, the same key should do
   what it always did.

What the hotkey cannot do (this is a limit of where the firmware lets the patch in, not a bug):

- For the first few seconds right after an input switch, while the name of the new input (for example `DP Alt`) is
  shown in the top right corner, the firmware ignores all keys, including this one. As soon as that label disappears and
  the monitor is searching for a signal, the key works again, also on a black screen and also on "No Signal".
- If the monitor has already gone into power saving (screen off), the first key press only wakes it
  up, as before. Press the key again to switch.
- In PBP/PIP (two pictures) mode the hotkey is switched off and the key works as before.

---

## Upgrading from the older version without the hotkey

If you installed this patch before the hotkey existed (step 4 `info` shows `stock 0.08 + auto-KVM patch`, CRC `0x95`),
only two sectors have to change. Do steps 1 and 2 first, then run (one line):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 flashsector -Mask 0x200 -Backup .\firmware\autokvm_nohotkey_code.bin -Image .\firmware\autokvm_code.bin -Sector 0x9F000,0x97000 -IUnderstand
```

It must end with `ALL SECTORS WRITTEN AND VERIFIED`, with `HW CRC 0xA0` for `0x09F000` and `HW CRC 0x54` for
`0x097000`. Then unplug the power, wait 5 seconds, plug it back in, and do the checks in step 7.

---

## Changing which inputs the hotkey switches

The two inputs are two numbers at the top of `patch/mkpatch.py`:

```python
HOTKEY_ENABLED = True
HOTKEY_A = 2
HOTKEY_B = 3
```

The input numbers are:

| Number | Input |
|---|---|
| `0` | HDMI 1 |
| `1` | HDMI 2 |
| `2` | DisplayPort (DP) |
| `3` | USB-C (DP ALT) |

The rule is: **if the current input is `HOTKEY_A`, the key switches to `HOTKEY_B`. From any other input, it switches to
`HOTKEY_A`.** `HOTKEY_A` and `HOTKEY_B` must be different.

The hotkey only chooses the **picture** input. Which computer the **USB hub** goes to is still remembered per input,
exactly as described at the top: switch to an input, set "USB Port Select" in the on-screen menu once, and from then on
that input always takes the hub with it. So every combination of "picture input + USB side" is possible. Examples:

| What you want | `HOTKEY_A` | `HOTKEY_B` | USB setting to make once in the menu |
|---|---|---|---|
| DP + USB-B <-> USB-C + USB-C (the default) | `2` | `3` | nothing, these are the defaults |
| USB-C + USB-C <-> HDMI 1 + USB-B | `3` | `0` | nothing, these are the defaults |
| DP + USB-B <-> HDMI 1 + USB-C | `2` | `0` | on HDMI 1, set "USB Port Select" to C-Type |
| HDMI 1 + USB-B <-> HDMI 2 + USB-C | `0` | `1` | on HDMI 2, set "USB Port Select" to C-Type |
| DP + USB-C <-> HDMI 1 + USB-B | `2` | `0` | on DP, set "USB Port Select" to C-Type |
| no hotkey at all | set `HOTKEY_ENABLED = False` | | |

To build and install your own version (this example uses `HOTKEY_A = 3`, `HOTKEY_B = 0`; use your own numbers):

1. Edit the two numbers in `patch/mkpatch.py` and save the file.
2. Build the new code area:

   ```powershell
   python .\patch\mkpatch.py .\firmware\stock_code.bin .\firmware\my_code.bin
   ```

   It prints `OUT code area SHA256 ...` and, below it, a line that starts with `'` and contains that SHA256.
3. Test it. Pass the same two numbers at the end. Both commands must end with `ALL PASS`:

   ```powershell
   python .\patch\test_hotkey.py .\firmware\stock_code.bin .\firmware\my_code.bin 3 0
   python .\patch\test_autokvm.py .\firmware\stock_code.bin .\firmware\my_code.bin
   ```

4. Tell the flash tool that this new file is allowed. Open `tools/nvisp.ps1` in a text editor, find the block that
   starts with `$KnownCode = @{`, and paste the line that `mkpatch.py` printed in step 2 as a new line inside that block
   (before the closing `}`). Save the file. Without this, `nvisp.ps1` refuses the file, which is on purpose.
5. Flash it. `-Backup` must be the file that is in the monitor right now:

   - If the monitor has the default patch from this repository (`firmware\autokvm_code.bin`), only the sector with the
     two numbers changes:

     ```powershell
     pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 flashsector -Mask 0x200 -Backup .\firmware\autokvm_code.bin -Image .\firmware\my_code.bin -Sector 0x9F000 -IUnderstand
     ```

   - If the monitor still has the original firmware, use step 6 with `-Image .\firmware\my_code.bin` instead of
     `autokvm_code.bin` (same four sectors, same order).
   - If you set `HOTKEY_ENABLED = False`, use `-Sector 0x97000,0x9F000` (hook first, then the code it jumps to).

   If `nvisp.ps1` says a sector `equals backup=False equals target=False`, the `-Backup` file is not what is in the
   monitor. Nothing has been written at that point; find the right `-Backup` file and run the command again.
6. Unplug the power, wait 5 seconds, plug it back in, and test the key.

Keep `my_code.bin` (and the line you added to `nvisp.ps1`): next time it is the `-Backup` file.

---

## How to remove the patch again

This writes the original bytes back into the same four sectors. Note that `-Backup` and `-Image` are swapped compared to
step 6, and the sector order is reversed, so the hooks are removed before the code they jump to:

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 flashsector -Mask 0x200 -Backup .\firmware\autokvm_code.bin -Image .\firmware\stock_code.bin -Sector 0x9B000,0x97000,0x8F000,0x9F000 -IUnderstand
```

If you built your own version, use your own file as `-Backup`. To remove only the hotkey and keep the auto-KVM part,
use `-Image .\firmware\autokvm_nohotkey_code.bin -Sector 0x97000,0x9F000` instead.

Then unplug the power and plug it back in. The four bytes per input that the patch stored in the settings EEPROM
(addresses `0x1F0` to `0x1F3`) stay there, but the original firmware never reads them, so they do no harm.

---

## If something goes wrong

| What happened | What to do |
|---|---|
| A script says the monitor or a file is unknown, or a check fails **before** "erasing" | Nothing was written. Unplug the power to unfreeze the monitor if needed. Do not try to force it. |
| `VERIFY FAILED`, an error, or a crash **after** "erasing" started | **Do not unplug the monitor.** It is still in programming mode, which is handled by the chip's hardware and does not need the firmware. Run exactly the same `flashsector` command again. Sectors that are already correct are skipped, the others are written again. |
| The PC crashed or the cable was pulled during flashing | Unplug the monitor power, plug it back in, and run `list` and `probe`. Programming mode is handled by hardware, so `0x94` should still answer even if the firmware is damaged (not tested). Then run the same `flashsector` command again (to finish) or the removal command (to go back). |
| DisplayPort does not work any more | Use the HDMI cable and its mask from step 1 instead. |
| The monitor does not start and `0x94` does not answer on DisplayPort or HDMI | Open the monitor and rewrite the flash chip with an SPI programmer (CH341A or similar) using **your own full backup from step 3**. Without that backup you can only write the code area; the HDCP keys would be missing and protected video would no longer play. |

---

## How it works (for the curious and for doing it by hand)

### Talking to the monitor

The DisplayPort and HDMI cables carry a small I2C bus (DDC), which normally carries the EDID and DDC/CI commands.
NVIDIA's driver lets programs send raw I2C transactions on it through NVAPI (`NvAPI_I2CWrite` and `NvAPI_I2CRead`).
One quirk: on this setup the driver ignores the "register address" field, so a register read is done as a 1-byte write
(the register number) followed by a plain read.

The Realtek scaler has a hardware programming interface (ISP) at I2C address `0x94` (7-bit `0x4A`). As far as I know it
is handled by the chip's hardware, so it should keep working even if the firmware is damaged (I have not tested that
case). Its registers:

| Register | Meaning |
|---|---|
| `0x6F` | Control. Write `0x80` to enter programming mode (the 8051 stops). Write `0x84` to start a CRC, `0xA0` to start a page program. Bit `0x40` = busy, bit `0x02` = CRC done. |
| `0x60` | Command setup: `(type << 5) \| (number_of_written_bytes << 3) \| (number_of_read_bytes << 1)`; set bit 0 to start, it clears when done. Type 2 = command that reads, type 3 = command that writes (the chip sends WREN first by itself). |
| `0x61` | SPI opcode |
| `0x64`, `0x65`, `0x66` | Address bytes (high, middle, low), or data bytes for a command |
| `0x67`, `0x68`, `0x69` | Result bytes of a command |
| `0x62`, `0x63`, `0x6A`, `0x6B`, `0x6D`, `0x6E` | Opcode setup for the flash chip. For this Macronix chip: `06`, `50`, `03`, `0B`, `02`, `05` |
| `0x70` | Data port: read flash data from it, or push data for programming into it |
| `0x71` | Program length minus 1 (`0xFF` for a 256-byte page) |
| `0x72`, `0x73`, `0x74` | End address for the CRC |
| `0x75` | CRC result. It is a CRC-8 with polynomial `0x07`, initial value 0, no reflection, no final XOR. |

The sequences the scripts use:

- **Read the JEDEC ID:** `0x60=0x46`, `0x61=0x9F`, `0x60=0x47`, wait for bit 0 of `0x60` to clear, read `0x67..0x69`.
- **Read the status register:** `0x60=0x42` (type 2, one result byte), `0x61=0x05`, `0x60=0x43`, wait, read `0x67`.
- **Write the status register:** `0x60=0x68` (type 3, one written byte), `0x61=0x01`, `0x64=value`, `0x60=0x69`, wait.
- **Read flash:** `0x60=0x46`, `0x61=0x03`, address into `0x64..0x66`, `0x60=0x47`, wait, then read bytes from `0x70`
  (16 bytes per I2C transaction).
- **Erase a 4 KiB sector:** `0x60=0x78` (type 3, three written bytes), `0x61=0x20`, address into `0x64..0x66`,
  `0x60=0x79`, then wait until bit `0x40` of `0x6F` clears.
- **Program a 256-byte page:** `0x71=0xFF`, address into `0x64..0x66`, write the 256 bytes to `0x70` (16 bytes per
  I2C transaction, each one starting with the register byte `0x70`), `0x6F=0xA0`, wait until bit `0x40` of `0x6F` clears.
- **Hardware CRC:** start address into `0x64..0x66`, end address into `0x72..0x74`, `0x6F=0x84`, wait until bit `0x02` of
  `0x6F` is set, read `0x75`.
- **Leave programming mode:** unplug the monitor's power.

### The patch

The firmware is Keil C51 code for an 8051 with 64 KiB banks; flash offset = bank x `0x10000` + address. The input is
stored in XDATA `CE75` (0 = HDMI1, 1 = HDMI2, 2 = DP, 3 = DP ALT) and USB Port Select in `CEBD` (0 = B-Type, 1 = C-Type).
The user settings live in a separate I2C EEPROM, which the firmware writes with `0:005E` and reads with `0:DB3B`.
I mapped every EEPROM address the firmware uses; the 16-byte page `0x1F0` to `0x1FF` is never used, so the patch keeps
one byte per input at `0x1F0 + input`, stored as `0xA0 | usb`. Any other value means "never set".

The patch has three small hooks. All new code is placed in erased (`FF`) space at the end of a bank:

- **USB menu hook** (`9:BF01` jumps to new code at `9:FF00`): when you change USB Port Select in the menu, the firmware
  first switches the hub exactly as before (`E:A18B`), then the new code stores the value for the current input in
  the EEPROM.
- **Input switch hook** (`8:FE84` jumps to new code at `8:FF00`): inside the firmware's SetInput function, just before
  the real input switch, the new code reads the stored value for the new input (or the default), puts it into `CEBD`,
  and, only if it changed, asks the firmware's own scheduler to run its own "apply USB" command (command `0x12`,
  100 ms later, with the firmware's own retry on failure).
- **Hotkey hook** (`9:7F75`, the first instruction of the on-screen-menu main loop, jumps to new code at `9:FF30`):
  the key scanner writes the code of a newly pressed key into `D221` once per loop and `0x0A` otherwise. The function
  key closest to the joystick is code `7`. If that key was just pressed, no menu is open (`D21E:D21F` = 0), PBP is off
  (`CEC3` = 0), and the monitor's mode is 2 (setting up the picture / searching for a signal) or 3 (running), the new
  code makes exactly the same calls the original input menu makes when you press OK on a new input (`9:C9A0` to
  `9:C9C6`: close the menu, store the input in `CE75`, call SetInput, which also triggers the USB hook above), then marks
  the key as used (`D221 = 0x0A`) and lets the loop continue as normal. In every other case the loop runs exactly as
  before. The rule "A goes to B, anything else goes to A" is two `CJNE`/`MOV` instructions at `9:FF69` to `9:FF71`.

All changed bytes are listed in `firmware/autokvm_patch.txt`. The full reasoning, including what was ruled out and
why, is in `re/NOTES.zh-CN.md` (in Chinese).

### Doing it by hand with an SPI programmer instead

If you prefer a programmer to the video cable: read the whole flash chip (for example with `flashrom` and a CH341A),
keep that file as your backup, run `python patch/mkpatch.py your_dump.bin patched.bin`, and write `patched.bin` back.
`mkpatch.py` refuses to run if your firmware is not the known version. The flash chip is write protected by its status
register (`0xFC`), so your programmer software may have to remove the protection first. Only the code area changes;
everything from `0x0F0000` on, including your HDCP keys, stays exactly as it was in your own dump.

---

## License

The scripts and tools (`tools/`, `patch/`, `re/`) are under the MIT license; see `LICENSE`.
The firmware files in `firmware/` contain Acer/Realtek code. They are not covered by that license; they are provided
only so that owners of this monitor can check and repair their own device.
