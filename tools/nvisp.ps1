# Realtek ISP over NVAPI I2C for the Acer Predator XB273U GX (Realtek RTD2718Q scaler, Macronix 4 MiB SPI flash).
# Needs: Windows, an NVIDIA graphics card, the monitor connected by DisplayPort (or HDMI), PowerShell 7 (pwsh).
#
#   pwsh .\nvisp.ps1 list                                   read-only: find the monitor on every output, print its -Mask
#   pwsh .\nvisp.ps1 probe -Mask 0x...                      read-only: does the ISP address 0x94 answer on that output?
#   pwsh .\nvisp.ps1 info -Mask 0x... -IUnderstand          enters ISP mode (the screen freezes), then only READS:
#                                                            flash chip ID, status register, and a hardware CRC of the
#                                                            code area that tells which known firmware is installed
#   pwsh .\nvisp.ps1 flashsector -Mask 0x... -Backup cur.bin -Image new.bin -Sector 0x9F000,0x8F000,0x9B000 -IUnderstand
#                                                            erases and writes only the listed 4 KiB sectors, then verifies
#   (add -Restore instead of -Image to write the -Backup content back into the listed sectors)
#
# -Backup = what the flash holds NOW. -Image = what you want. Each can be a full 4 MiB dump or a 960 KiB code-area file
# (firmware/*.bin in the repository). Only the code area (0x000000-0x0EFFFF) is ever compared or written, and both files
# must be one of the known images listed below (checked by SHA256), so a wrong or corrupted file is refused.
#
# Safety rules enforced in code:
#   * Chip erase / block erase opcodes cannot be sent. SPI opcodes allowed in 0x61: 9F 03 05 15 (reads) and 20 (sector erase).
#   * Erase/program addresses must lie inside the one sector currently armed (ArmSector); only sectors listed in -Sector,
#     all below 0xF0000 (code banks), are ever armed. Settings, EDID and HDCP keys (0x3E0000+) are never touched.
#   * Status register: the only writes allowed are 0xC0 (temporarily clear BP3..0, keep SRWD+QE) and 0xFC (restore the
#     factory value). flashsector unprotects only if the register reads exactly 0xFC (or 0xC0), and re-protects after verify.
#   * Before anything is erased, every listed sector is read and must equal -Backup (or already equal -Image).
#   * After writing, every sector is read back byte by byte and checked with the scaler's hardware CRC. All waits time out.
param(
    [Parameter(Position = 0)][ValidateSet('list', 'probe', 'info', 'flashsector')][string]$Mode = 'list',
    [string]$Mask = '',
    [int]$Gpu = 0,
    [switch]$IUnderstand,
    [string]$Image = '',
    [string]$Backup = '',
    [string]$Sector = '',
    [switch]$Restore          # flashsector: write the BACKUP's content to the sector, skipping the "flash == backup" pre-check
)
$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$CodeSize = 0xF0000   # code area = banks 0..14 = flash 0x000000-0x0EFFFF
# Known code areas: SHA256 of the first 0xF0000 bytes -> name. HW CRC-8 of the same bytes -> name (used by 'info').
$KnownCode = @{
    '8EBB186E65015FF9054F4E4537C668D2FE4220041CE87BF3D0915E050F28A818' = 'stock firmware 0.08 (2021-08-06)'
    '9A4A89ED76016F6E7A78798BE9B8C455CF78C89F8841CCCCF5F4DE4FF024CC91' = 'stock 0.08 + auto-KVM patch'
    'AC972D42D6B9FEC8D21DA2E6C6EE4D31266BC9E443427243B7CC2F8CD7D7B7EF' = 'stock 0.08 + "Informat10n" test string'
    '245666F139A7E64C2C1F087C0A1AF38938BC668631ABE08571AC469C462F4CF4' = 'stock 0.08 + "Informat10n" + auto-KVM patch'
    'E36EFF1B840C3F8E0A4B6F433F43918E3ED2CC655A3D82ED167C328D29BFE0F8' = 'stock 0.08 + auto-KVM patch + hotkey DP<->DP ALT'
    '09C1CBA6FADC1052DCB9FEF8D75D421A2E58019418C7B7D121E0EECADC2688BA' = 'stock 0.08 + "Informat10n" + auto-KVM patch + hotkey DP<->DP ALT'
    '93A080F4AC2FC5A9F0FD8428D99D68B914B384ECC20F29D5812033B956189CE3' = 'stock 0.08 + auto-KVM patch + hotkey v2 DP<->DP ALT'
    '938D7362D507E1BB8B58CB669C3F9E80A98C1F8E6D1CC446782027BE49E354CF' = 'stock 0.08 + "Informat10n" + auto-KVM patch + hotkey v2 DP<->DP ALT'
    'CD89A034A4E5076E17B4237E63194444F55B98C17B2DC0239F3FE23DC7C6F37E' = 'stock 0.08 + auto-KVM patch + hotkey v3 DP<->DP ALT'
    '443940E7C1B6E058A921FC665E4E4833E0C87AB9814BF3F3F832999204A3BFD4' = 'stock 0.08 + "Informat10n" + auto-KVM patch + hotkey v3 DP<->DP ALT'
}
$KnownCrc = @{ 0x7E = 'stock firmware 0.08 (2021-08-06)'; 0x95 = 'stock 0.08 + auto-KVM patch'
               0x89 = 'stock 0.08 + "Informat10n" test string'; 0x62 = 'stock 0.08 + "Informat10n" + auto-KVM patch'
               0x0A = 'stock 0.08 + auto-KVM patch + hotkey DP<->DP ALT'
               0xFD = 'stock 0.08 + "Informat10n" + auto-KVM patch + hotkey DP<->DP ALT'
               0x4B = 'stock 0.08 + auto-KVM patch + hotkey v2 DP<->DP ALT'
               0xBC = 'stock 0.08 + "Informat10n" + auto-KVM patch + hotkey v2 DP<->DP ALT'
               0x36 = 'stock 0.08 + auto-KVM patch + hotkey v3 DP<->DP ALT'
               0xC1 = 'stock 0.08 + "Informat10n" + auto-KVM patch + hotkey v3 DP<->DP ALT' }

$src = @'
using System;
using System.Runtime.InteropServices;

public static class NvIsp {
    [DllImport("nvapi64.dll", EntryPoint = "nvapi_QueryInterface", CallingConvention = CallingConvention.Cdecl)]
    static extern IntPtr QI(uint id);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int D_Init();
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int D_Enum([Out] IntPtr[] h, out uint n);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int D_Outputs(IntPtr h, out uint mask);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int D_DispIds(IntPtr h, IntPtr ids, ref uint n, uint flags);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int D_I2C(IntPtr h, IntPtr info);
    static D_Init fInit; static D_Enum fEnum; static D_Outputs fOut; static D_DispIds fIds; static D_I2C fRead, fWrite;
    static T F<T>(uint id) where T : class {
        IntPtr p = QI(id);
        if (p == IntPtr.Zero) throw new Exception(string.Format("nvapi_QueryInterface(0x{0:X8}) = NULL", id));
        return Marshal.GetDelegateForFunctionPointer(p, typeof(T)) as T;
    }
    public static void Init() {
        fInit = F<D_Init>(0x0150E828); fEnum = F<D_Enum>(0xE5AC921F); fOut = F<D_Outputs>(0x1730BFC9);
        fIds = F<D_DispIds>(0x0078DBA2); fRead = F<D_I2C>(0x2FDE12C5); fWrite = F<D_I2C>(0xE812EB07);
        int r = fInit(); if (r != 0) throw new Exception("NvAPI_Initialize = " + r);
    }
    public static IntPtr[] Gpus() {
        IntPtr[] h = new IntPtr[64]; uint n; int r = fEnum(h, out n);
        if (r != 0) throw new Exception("EnumPhysicalGPUs = " + r);
        IntPtr[] o = new IntPtr[n]; Array.Copy(h, o, n); return o;
    }
    public static uint Outputs(IntPtr g) { uint m; return fOut(g, out m) == 0 ? m : 0; }
    public static uint[] DisplayIds(IntPtr g) {
        uint n = 0; if (fIds(g, IntPtr.Zero, ref n, 0) != 0 || n == 0) return new uint[0];
        IntPtr buf = Marshal.AllocHGlobal((int)(16 * n));
        try {
            for (int i = 0; i < n * 16; i += 4) Marshal.WriteInt32(buf, i, 0);
            for (int i = 0; i < n; i++) Marshal.WriteInt32(buf, i * 16, 16 | (3 << 16));
            if (fIds(g, buf, ref n, 0) != 0) return new uint[0];
            uint[] o = new uint[n]; for (int i = 0; i < n; i++) o[i] = (uint)Marshal.ReadInt32(buf, i * 16 + 8); return o;
        } finally { Marshal.FreeHGlobal(buf); }
    }

    // Raw transaction (no register phase: the driver ignores it on this setup). dev8 = 8-bit address.
    static int Xfer(bool write, IntPtr g, uint mask, byte dev8, byte[] data, int len) {
        IntPtr info = Marshal.AllocHGlobal(64), pReg = Marshal.AllocHGlobal(1), pData = Marshal.AllocHGlobal(Math.Max(len, 1));
        try {
            for (int i = 0; i < 64; i += 4) Marshal.WriteInt32(info, i, 0);
            Marshal.WriteByte(pReg, 0);
            if (write) Marshal.Copy(data, 0, pData, len); else for (int i = 0; i < len; i++) Marshal.WriteByte(pData, i, 0);
            Marshal.WriteInt32(info, 0, 64 | (3 << 16)); Marshal.WriteInt32(info, 4, (int)mask);
            Marshal.WriteByte(info, 8, 1); Marshal.WriteByte(info, 9, dev8);
            Marshal.WriteIntPtr(info, 16, pReg); Marshal.WriteInt32(info, 24, 0);
            Marshal.WriteIntPtr(info, 32, pData); Marshal.WriteInt32(info, 40, len);
            Marshal.WriteInt32(info, 44, 0xFFFF); Marshal.WriteInt32(info, 48, 0);
            int r = write ? fWrite(g, info) : fRead(g, info);
            if (!write && r == 0) Marshal.Copy(pData, data, 0, len);
            return r;
        } finally { Marshal.FreeHGlobal(info); Marshal.FreeHGlobal(pReg); Marshal.FreeHGlobal(pData); }
    }
    public static int Read(IntPtr g, uint mask, byte dev8, byte reg, byte[] buf, int len) {
        int r = Xfer(true, g, mask, dev8, new byte[] { reg }, 1);
        return r != 0 ? r : Xfer(false, g, mask, dev8, buf, len);
    }

    // ---------------- Realtek ISP, slave 0x4A (0x94) ----------------
    const byte ISP = 0x94;
    public static IntPtr G; public static uint M;
    static bool wrsrOk = false;
    static int armLo = -1, armHi = -1;   // the only writable flash range
    public static void ArmSector(int start) {
        if ((start & 0xFFF) != 0) throw new Exception("sector not 4K aligned");
        armLo = start; armHi = start + 0x1000;
    }
    static void CheckArmed(int a, int len) {
        if (armLo < 0 || a < armLo || a + len > armHi) throw new Exception(string.Format("BLOCKED: write/erase at 0x{0:X6}+{1} outside armed sector", a, len));
    }

    static void W(byte reg, byte val) {
        switch (reg) {
            case 0x60: case 0x64: case 0x65: case 0x66: case 0x71: case 0x72: case 0x73: case 0x74: break;
            case 0x61:
                if (val == 0x01 && wrsrOk) break;
                if (val != 0x9F && val != 0x03 && val != 0x05 && val != 0x15 && val != 0x20)
                    throw new Exception(string.Format("BLOCKED: SPI opcode 0x{0:X2}", val));
                break;
            case 0x6F:
                if (val != 0x80 && val != 0x84 && val != 0xA0) throw new Exception(string.Format("BLOCKED: 0x6F=0x{0:X2}", val));
                break;
            case 0x62: if (val != 0x06) throw new Exception("BLOCKED 0x62"); break;
            case 0x63: if (val != 0x50) throw new Exception("BLOCKED 0x63"); break;
            case 0x6A: if (val != 0x03) throw new Exception("BLOCKED 0x6A"); break;
            case 0x6B: if (val != 0x0B) throw new Exception("BLOCKED 0x6B"); break;
            case 0x6D: if (val != 0x02) throw new Exception("BLOCKED 0x6D"); break;
            case 0x6E: if (val != 0x05) throw new Exception("BLOCKED 0x6E"); break;
            default: throw new Exception(string.Format("BLOCKED: ISP reg 0x{0:X2}", reg));
        }
        int r = Xfer(true, G, M, ISP, new byte[] { reg, val }, 2);
        if (r != 0) throw new Exception(string.Format("ISP write reg 0x{0:X2} failed: {1}", reg, r));
    }
    public static byte R(byte reg) {
        byte[] b = new byte[1]; int r = Read(G, M, ISP, reg, b, 1);
        if (r != 0) throw new Exception(string.Format("ISP read reg 0x{0:X2} failed: {1}", reg, r));
        return b[0];
    }
    static void WaitBit(byte reg, byte bit, bool wantSet, int timeoutMs, string what) {
        var sw = System.Diagnostics.Stopwatch.StartNew();
        while (true) {
            bool set = (R(reg) & bit) != 0;
            if (set == wantSet) return;
            if (sw.ElapsedMilliseconds > timeoutMs) throw new Exception("timeout: " + what);
        }
    }
    public static bool EnterIsp() { W(0x6F, 0x80); return (R(0x6F) & 0x80) != 0; }

    // Generic SPI command. type: 2=read, 3=write-after-WREN. Returns up to 3 result bytes.
    static int Common(int type, byte op, int nReads, int nWrites, int value) {
        byte cfg = (byte)((type << 5) | (nWrites << 3) | (nReads << 1));
        W(0x60, cfg); W(0x61, op);
        if (nWrites == 3) { W(0x64, (byte)(value >> 16)); W(0x65, (byte)(value >> 8)); W(0x66, (byte)value); }
        else if (nWrites == 1) { W(0x64, (byte)value); }
        else if (nWrites != 0) throw new Exception("unsupported nWrites");
        W(0x60, (byte)(cfg | 1));
        WaitBit(0x60, 0x01, false, 2000, "0x60 busy");
        int v = 0; for (int i = 0; i < nReads; i++) v = (v << 8) | R((byte)(0x67 + i));
        return v;
    }
    public static int Jedec() { return Common(2, 0x9F, 3, 0, 0); }
    public static int Status() { return Common(2, 0x05, 1, 0, 0); }
    public static int Config() { return Common(2, 0x15, 1, 0, 0); }
    // WREN + WRSR(1 byte). Only the two known values are accepted.
    public static void WriteStatus(byte v) {
        if (v != 0xC0 && v != 0xFC) throw new Exception(string.Format("BLOCKED: status value 0x{0:X2}", v));
        wrsrOk = true;
        try { Common(3, 0x01, 0, 1, v); } finally { wrsrOk = false; }
        var sw = System.Diagnostics.Stopwatch.StartNew();
        while ((Status() & 0x01) != 0) { if (sw.ElapsedMilliseconds > 2000) throw new Exception("timeout: WRSR"); }
    }

    public static void ReadFlash(int addr, byte[] dst, int off, int len) {
        W(0x60, 0x46); W(0x61, 0x03);
        W(0x64, (byte)(addr >> 16)); W(0x65, (byte)(addr >> 8)); W(0x66, (byte)addr);
        W(0x60, 0x47);
        WaitBit(0x60, 0x01, false, 2000, "read busy");
        byte[] b = new byte[16];
        for (int p = 0; p < len; p += 16) {
            int n = Math.Min(16, len - p);
            int r = Read(G, M, ISP, 0x70, b, n);
            if (r != 0) throw new Exception(string.Format("read 0x70 @0x{0:X6}: {1}", addr + p, r));
            Array.Copy(b, 0, dst, off + p, n);
        }
    }
    public static byte HwCrc(int start, int end) {
        W(0x64, (byte)(start >> 16)); W(0x65, (byte)(start >> 8)); W(0x66, (byte)start);
        W(0x72, (byte)(end >> 16)); W(0x73, (byte)(end >> 8)); W(0x74, (byte)end);
        W(0x6F, 0x84);
        WaitBit(0x6F, 0x02, true, 60000, "CRC done");
        return R(0x75);
    }
    public static void SetupCmds() {   // Macronix (0xC2) opcode setup, as in RTD266xFlash
        W(0x62, 0x06); W(0x63, 0x50); W(0x6A, 0x03); W(0x6B, 0x0B); W(0x6D, 0x02); W(0x6E, 0x05);
    }
    public static void EraseSector(int addr) {
        CheckArmed(addr, 0x1000);
        Common(3, 0x20, 0, 3, addr);
        WaitBit(0x6F, 0x40, false, 5000, "erase done");
    }
    public static void ProgramPage(int addr, byte[] data, int off) {
        CheckArmed(addr, 256);
        if ((addr & 0xFF) != 0) throw new Exception("page not aligned");
        W(0x71, 0xFF);
        W(0x64, (byte)(addr >> 16)); W(0x65, (byte)(addr >> 8)); W(0x66, (byte)addr);
        for (int p = 0; p < 256; p += 16) {
            byte[] pkt = new byte[17]; pkt[0] = 0x70; Array.Copy(data, off + p, pkt, 1, 16);
            int r = Xfer(true, G, M, ISP, pkt, 17);
            if (r != 0) throw new Exception(string.Format("push 0x70 @+{0}: {1}", p, r));
        }
        W(0x6F, 0xA0);
        WaitBit(0x6F, 0x40, false, 2000, "program done");
    }
}
'@
if (-not ('NvIsp' -as [type])) { Add-Type -TypeDefinition $src -Language CSharp }

function Hex($b) { ($b | ForEach-Object { '{0:X2}' -f $_ }) -join ' ' }

function Find-Acer {
    $found = @()
    $gpus = [NvIsp]::Gpus()
    for ($gi = 0; $gi -lt $gpus.Length; $gi++) {
        $g = $gpus[$gi]
        $out = [NvIsp]::Outputs($g); $ids = [NvIsp]::DisplayIds($g)
        Write-Host ("GPU{0}: connectedOutputs=0x{1:X8} displayIds=[{2}]" -f $gi, $out, (($ids | ForEach-Object { '0x{0:X8}' -f $_ }) -join ', '))
        $cands = @(); for ($b = 0; $b -lt 32; $b++) { if ($out -band (1 -shl $b)) { $cands += [uint32](1 -shl $b) } }
        foreach ($m in $cands) {
            $e = New-Object byte[] 16
            $r = [NvIsp]::Read($g, $m, 0xA0, 0, $e, 16)
            if ($r -ne 0) { Write-Host ("  mask 0x{0:X8}: EDID read failed ({1})" -f $m, $r); continue }
            $isAcer = ($e[8] -eq 0x04 -and $e[9] -eq 0x72 -and $e[10] -eq 0x31 -and $e[11] -eq 0x08)
            Write-Host ("  mask 0x{0:X8}: EDID[8..11]={1} {2}" -f $m, (Hex $e[8..11]), $(if ($isAcer) { '<== Acer XB273U GX' } else { '' }))
            if ($isAcer) { $found += $m }
        }
    }
    return $found
}

function Read-Range([int]$addr, [int]$len) {
    $buf = New-Object byte[] $len
    for ($a = 0; $a -lt $len; $a += 256) { [NvIsp]::ReadFlash($addr + $a, $buf, $a, [Math]::Min(256, $len - $a)) }
    return , $buf
}

function Get-Crc8([byte[]]$b) {   # = scaler HW CRC (poly 0x07, init 0, no reflect, no xorout)
    $c = 0
    foreach ($x in $b) { $c = $c -bxor $x; for ($i = 0; $i -lt 8; $i++) { $c = if ($c -band 0x80) { (($c -shl 1) -bxor 0x07) -band 0xFF } else { ($c -shl 1) -band 0xFF } } }
    return $c
}

function Load-Code([string]$path, [string]$what) {
    # Accepts a full 4 MiB dump or a 960 KiB code-area file. Returns only the code area, after checking it is known.
    if (-not $path) { throw "$what file not given." }
    $b = [IO.File]::ReadAllBytes((Resolve-Path $path))
    if ($b.Length -ne 0x400000 -and $b.Length -ne $CodeSize) { throw "$what $path must be 4194304 or $CodeSize bytes, not $($b.Length)." }
    $code = [byte[]]$b[0..($CodeSize - 1)]
    $sha = [BitConverter]::ToString([Security.Cryptography.SHA256]::HashData($code)).Replace('-', '')
    if (-not $KnownCode.ContainsKey($sha)) { throw "$what $path : code area SHA256 $sha is not a known image. Refusing." }
    Write-Host ("{0}: {1}" -f $what, $KnownCode[$sha])
    return , $code
}

[NvIsp]::Init()
if ($Mode -eq 'list') { $null = Find-Acer; return }
if (-not $Mask) { throw 'Give -Mask (from list) to select the output.' }
[NvIsp]::G = [NvIsp]::Gpus()[$Gpu]; [NvIsp]::M = [Convert]::ToUInt32($Mask, 16)

if ($Mode -eq 'probe') {
    foreach ($d in 0xA0, 0x6E, 0x94, 0x22) {
        $b = New-Object byte[] 4; $r = [NvIsp]::Read([NvIsp]::G, [NvIsp]::M, [byte]$d, 0, $b, 4)
        Write-Host ("  dev 0x{0:X2}: {1}  {2}" -f $d, $(if ($r -eq 0) { 'ACK' } else { "no ack ($r)" }), (Hex $b))
    }
    return
}

if (-not $IUnderstand) { throw "$Mode enters ISP mode (monitor freezes until power-cycled). Re-run with -IUnderstand." }
if ($Mode -eq 'flashsector') {
    $bk = Load-Code $Backup '-Backup'
    $img = if ($Restore) { $bk } else { Load-Code $Image '-Image' }
}
if (-not [NvIsp]::EnterIsp()) { throw 'ISP enter failed (0x6F bit7 not set)' }
Write-Host 'ISP mode entered.'
$jed = [NvIsp]::Jedec(); Write-Host ('JEDEC  : {0:X6}' -f $jed)
if ($jed -ne 0xC22016) { throw 'Unexpected JEDEC ID, aborting.' }
$st = [NvIsp]::Status(); $cf = [NvIsp]::Config()
Write-Host ('Status : 0x{0:X2}  (SRWD={1} QE={2} BP3..0={3} WEL={4} WIP={5})' -f $st, (($st -shr 7) -band 1), (($st -shr 6) -band 1), (($st -shr 2) -band 0xF), (($st -shr 1) -band 1), ($st -band 1))
Write-Host ('Config : 0x{0:X2}' -f $cf)

if ($Mode -eq 'info') {
    Write-Host 'Computing the hardware CRC of the code area 0x000000-0x0EFFFF (a few seconds)...'
    $c = [NvIsp]::HwCrc(0, $CodeSize - 1)
    $name = if ($KnownCrc.ContainsKey([int]$c)) { $KnownCrc[[int]$c] } else { 'UNKNOWN - this is not a firmware this project knows. Do not flash.' }
    Write-Host ('Code area HW CRC-8 = 0x{0:X2}  ->  {1}' -f $c, $name)
    Write-Host 'Read-only info done. Unplug the monitor power cord, wait 5 seconds, plug it back in.'
    return
}

if ($Mode -eq 'flashsector') {
    # -Sector takes one sector or a comma list, written in the order given (put code before the hooks that jump to it).
    if (-not $Sector) { throw 'flashsector needs -Sector' }
    if (-not $Image -and -not $Restore) { throw 'flashsector needs -Image (or -Restore)' }
    $secs = @($Sector -split ',' | ForEach-Object { [Convert]::ToInt32($_.Trim(), 16) })
    foreach ($sec in $secs) {
        if (($sec -band 0xFFF) -ne 0) { throw ('Sector 0x{0:X6} not 4K aligned' -f $sec) }
        if ($sec -ge 0xF0000) { throw ('Sector 0x{0:X6} is outside the code banks; refusing.' -f $sec) }
    }
    for ($i = 0; $i -lt $img.Length; $i++) {
        if ($img[$i] -ne $bk[$i] -and -not ($secs -contains ($i -band 0xFFF000))) { throw ('Image differs from backup outside the listed sectors at 0x{0:X6}' -f $i) }
    }
    if ($st -ne 0xFC -and $st -ne 0xC0) { throw ('Unexpected status 0x{0:X2} (expected 0xFC or 0xC0); aborting.' -f $st) }
    # Pre-check every sector before touching any: it must hold the backup (or already the target: then it is skipped).
    $todo = @()
    foreach ($sec in $secs) {
        $cur = Read-Range $sec 0x1000
        $isBk = [Linq.Enumerable]::SequenceEqual([byte[]]$cur, [byte[]]$bk[$sec..($sec + 0xFFF)])
        $isNew = [Linq.Enumerable]::SequenceEqual([byte[]]$cur, [byte[]]$img[$sec..($sec + 0xFFF)])
        Write-Host ('Sector 0x{0:X6}: equals backup={1} equals target={2}' -f $sec, $isBk, $isNew)
        if ($isNew) { continue }
        if (-not $isBk -and -not $Restore) { throw ('Sector 0x{0:X6} matches neither backup nor target; nothing written. Aborting.' -f $sec) }
        $todo += $sec
    }
    if ($todo.Count -eq 0) { Write-Host 'All sectors already hold the target. Nothing to do. Power-cycle the monitor.'; return }
    [NvIsp]::SetupCmds()
    if ($st -ne 0xC0) {
        Write-Host 'Clearing block-protect bits (status 0xFC -> 0xC0)...'
        [NvIsp]::WriteStatus(0xC0)
        $st2 = [NvIsp]::Status(); Write-Host ('Status now 0x{0:X2}' -f $st2)
        if ($st2 -ne 0xC0) { throw 'Status register did not change to 0xC0; nothing erased. Aborting.' }
    }
    foreach ($sec in $todo) {
        Write-Host ('--- Sector 0x{0:X6}: erasing...' -f $sec)
        [NvIsp]::ArmSector($sec)
        [NvIsp]::EraseSector($sec)
        $er = Read-Range $sec 0x1000
        $ff = ($er | Where-Object { $_ -ne 0xFF }).Count
        Write-Host ("After erase: {0} non-FF bytes" -f $ff)
        if ($ff -ne 0) { Write-Host 'WARNING: erase incomplete; will still program and verify.' }
        $new = [byte[]]$img[$sec..($sec + 0xFFF)]
        for ($p = 0; $p -lt 0x1000; $p += 256) {
            $allFF = $true; for ($k = 0; $k -lt 256; $k++) { if ($new[$p + $k] -ne 0xFF) { $allFF = $false; break } }
            if (-not $allFF) { [NvIsp]::ProgramPage($sec + $p, $new, $p) }
        }
        $vr = Read-Range $sec 0x1000
        $bad = 0; for ($k = 0; $k -lt 0x1000; $k++) { if ($vr[$k] -ne $new[$k]) { $bad++ } }
        $hc = [NvIsp]::HwCrc($sec, $sec + 0xFFF); $sc = Get-Crc8 $new
        Write-Host ('Verify: {0} mismatching bytes; HW CRC 0x{1:X2}, expected 0x{2:X2}' -f $bad, $hc, $sc)
        if ($bad -ne 0 -or $hc -ne $sc) {
            [IO.File]::WriteAllBytes((Join-Path $Here ('verify_fail_{0:X6}.bin' -f $sec)), $vr)
            Write-Host 'VERIFY FAILED. Stopped here, flash left unprotected. Do NOT power-cycle yet.'
            return
        }
    }
    [NvIsp]::WriteStatus(0xFC); $st3 = [NvIsp]::Status()
    Write-Host ('Re-protected, status 0x{0:X2}' -f $st3)
    Write-Host 'ALL SECTORS WRITTEN AND VERIFIED. Power-cycle the monitor.'
}
