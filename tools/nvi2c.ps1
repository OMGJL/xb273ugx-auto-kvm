# NVAPI raw I2C tool for Acer XB273U GX (Realtek scaler) - read-only probe & flash dump
# Usage:
#   .\nvi2c.ps1 list                      # enumerate GPUs/outputs, read EDID, find the Acer (read-only)
#   .\nvi2c.ps1 probe                     # read ISP slave 0x94 regs 0x60-0x6F (read-only, no writes)
#   .\nvi2c.ps1 dump -IUnderstand         # enter ISP (monitor will freeze), read JEDEC + whole flash twice
# SAFETY: the only SPI opcodes this script can send are 0x9F (JEDEC ID) and 0x03 (READ).
#         The only 0x94 registers it can write are 0x6F, 0x60, 0x61, 0x64, 0x65, 0x66.
param(
    [Parameter(Position = 0)][ValidateSet('list', 'probe', 'dump')][string]$Mode = 'list',
    [switch]$IUnderstand,
    [string]$Mask = '',          # force displayMask/displayId (hex), e.g. 0x1 ; default = auto-detect Acer
    [int]$Gpu = -1,
    [string]$OutDir = ''
)
$ErrorActionPreference = 'Stop'
if (-not $OutDir) { $OutDir = Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not $OutDir) { $OutDir = (Get-Location).Path }

$src = @'
using System;
using System.Runtime.InteropServices;
using System.Collections.Generic;

public static class NvI2C {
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
        if (p == IntPtr.Zero) throw new Exception(string.Format("nvapi_QueryInterface(0x{0:X8}) returned NULL", id));
        return Marshal.GetDelegateForFunctionPointer(p, typeof(T)) as T;
    }

    public static void Init() {
        fInit = F<D_Init>(0x0150E828);
        fEnum = F<D_Enum>(0xE5AC921F);
        fOut  = F<D_Outputs>(0x1730BFC9);
        fIds  = F<D_DispIds>(0x0078DBA2);
        fRead = F<D_I2C>(0x2FDE12C5);
        fWrite= F<D_I2C>(0xE812EB07);
        int r = fInit(); if (r != 0) throw new Exception("NvAPI_Initialize = " + r);
    }

    public static IntPtr[] Gpus() {
        IntPtr[] h = new IntPtr[64]; uint n;
        int r = fEnum(h, out n); if (r != 0) throw new Exception("EnumPhysicalGPUs = " + r);
        IntPtr[] o = new IntPtr[n]; Array.Copy(h, o, n); return o;
    }

    public static uint Outputs(IntPtr g) { uint m; int r = fOut(g, out m); if (r != 0) return 0; return m; }

    public static uint[] DisplayIds(IntPtr g) {
        uint n = 0; int r = fIds(g, IntPtr.Zero, ref n, 0);
        if (r != 0 || n == 0) return new uint[0];
        IntPtr buf = Marshal.AllocHGlobal((int)(16 * n));
        try {
            for (int i = 0; i < n; i++) { for (int k = 0; k < 16; k += 4) Marshal.WriteInt32(buf, i * 16 + k, 0); Marshal.WriteInt32(buf, i * 16, 16 | (3 << 16)); }
            r = fIds(g, buf, ref n, 0); if (r != 0) return new uint[0];
            uint[] o = new uint[n];
            for (int i = 0; i < n; i++) o[i] = (uint)Marshal.ReadInt32(buf, i * 16 + 8);
            return o;
        } finally { Marshal.FreeHGlobal(buf); }
    }

    // Single raw I2C transaction (no register-address phase). dev8 = 8-bit (left-shifted) address.
    // NOTE: on this driver/DP path the regAddr phase of NvAPI_I2CRead is ignored, so register reads are
    // done as: raw write [reg] (sets pointer, writes no data) + raw read.
    static int Xfer(bool write, IntPtr g, uint mask, byte dev8, byte[] data, int len) {
        IntPtr info = Marshal.AllocHGlobal(64), pReg = Marshal.AllocHGlobal(1), pData = Marshal.AllocHGlobal(Math.Max(len, 1));
        try {
            for (int i = 0; i < 64; i += 4) Marshal.WriteInt32(info, i, 0);
            Marshal.WriteByte(pReg, 0);
            if (write) Marshal.Copy(data, 0, pData, len); else for (int i = 0; i < len; i++) Marshal.WriteByte(pData, i, 0);
            Marshal.WriteInt32(info, 0, 64 | (3 << 16));
            Marshal.WriteInt32(info, 4, (int)mask);
            Marshal.WriteByte(info, 8, 1);
            Marshal.WriteByte(info, 9, dev8);
            Marshal.WriteIntPtr(info, 16, pReg);
            Marshal.WriteInt32(info, 24, 0);
            Marshal.WriteIntPtr(info, 32, pData);
            Marshal.WriteInt32(info, 40, len);
            Marshal.WriteInt32(info, 44, 0xFFFF);
            Marshal.WriteInt32(info, 48, 0);
            int r = write ? fWrite(g, info) : fRead(g, info);
            if (!write && r == 0) Marshal.Copy(pData, data, 0, len);
            return r;
        } finally { Marshal.FreeHGlobal(info); Marshal.FreeHGlobal(pReg); Marshal.FreeHGlobal(pData); }
    }

    // Register read: write the 1-byte pointer only, then read. Never writes register contents.
    public static int Read(IntPtr g, uint mask, byte dev8, byte reg, byte[] buf, int len) {
        int r = Xfer(true, g, mask, dev8, new byte[] { reg }, 1);
        if (r != 0) return r;
        return Xfer(false, g, mask, dev8, buf, len);
    }

    // ---- Realtek ISP (slave 0x4A -> 0x94). Writes are whitelisted. ----
    const byte ISP = 0x94;
    static readonly byte[] AllowedRegs = { 0x6F, 0x60, 0x61, 0x64, 0x65, 0x66 };
    static readonly byte[] AllowedOps  = { 0x9F, 0x03 };

    public static void IspWrite(IntPtr g, uint mask, byte reg, byte val) {
        if (Array.IndexOf(AllowedRegs, reg) < 0) throw new Exception(string.Format("BLOCKED: write to ISP reg 0x{0:X2} not allowed", reg));
        if (reg == 0x61 && Array.IndexOf(AllowedOps, val) < 0) throw new Exception(string.Format("BLOCKED: SPI opcode 0x{0:X2} not allowed", val));
        int r = Xfer(true, g, mask, ISP, new byte[] { reg, val }, 2);
        if (r != 0) throw new Exception(string.Format("ISP write reg 0x{0:X2} failed: {1}", reg, r));
    }
    public static byte IspRead(IntPtr g, uint mask, byte reg) {
        byte[] b = new byte[1]; int r = Read(g, mask, ISP, reg, b, 1);
        if (r != 0) throw new Exception(string.Format("ISP read reg 0x{0:X2} failed: {1}", reg, r));
        return b[0];
    }
    static void WaitDone(IntPtr g, uint mask) {
        for (int i = 0; i < 1000; i++) { if ((IspRead(g, mask, 0x60) & 1) == 0) return; }
        throw new Exception("timeout waiting for 0x60 bit0 to clear");
    }
    public static bool EnterIsp(IntPtr g, uint mask) {
        IspWrite(g, mask, 0x6F, 0x80);
        return (IspRead(g, mask, 0x6F) & 0x80) != 0;
    }
    public static byte[] JedecId(IntPtr g, uint mask) {
        IspWrite(g, mask, 0x60, (byte)((2 << 5) | (0 << 3) | (3 << 1)));   // 0x46: read, 0 writes, 3 reads
        IspWrite(g, mask, 0x61, 0x9F);
        IspWrite(g, mask, 0x60, (byte)(((2 << 5) | (3 << 1)) | 1));
        WaitDone(g, mask);
        return new byte[] { IspRead(g, mask, 0x67), IspRead(g, mask, 0x68), IspRead(g, mask, 0x69) };
    }
    // Issue a fresh READ (0x03) at addr, then read 'len' bytes from data port 0x70 in 16-byte NVAPI chunks.
    public static void ReadFlash(IntPtr g, uint mask, int addr, byte[] dst, int off, int len) {
        IspWrite(g, mask, 0x60, 0x46);
        IspWrite(g, mask, 0x61, 0x03);
        IspWrite(g, mask, 0x64, (byte)(addr >> 16));
        IspWrite(g, mask, 0x65, (byte)(addr >> 8));
        IspWrite(g, mask, 0x66, (byte)addr);
        IspWrite(g, mask, 0x60, 0x47);
        WaitDone(g, mask);
        byte[] b = new byte[16];
        for (int p = 0; p < len; p += 16) {
            int n = Math.Min(16, len - p);
            int r = Read(g, mask, ISP, 0x70, b, n);
            if (r != 0) throw new Exception(string.Format("read 0x70 @0x{0:X6} failed: {1}", addr + p, r));
            Array.Copy(b, 0, dst, off + p, n);
        }
    }
}
'@
if (-not ('NvI2C' -as [type])) { Add-Type -TypeDefinition $src -Language CSharp }

function Hex($b) { ($b | ForEach-Object { '{0:X2}' -f $_ }) -join ' ' }

function Read-Edid($g, [uint32]$m) {
    $e = New-Object byte[] 128
    for ($o = 0; $o -lt 128; $o += 16) {
        $c = New-Object byte[] 16
        $r = [NvI2C]::Read($g, $m, 0xA0, [byte]$o, $c, 16)
        if ($r -ne 0) { return $null }
        [Array]::Copy($c, 0, $e, $o, 16)
    }
    return , $e
}

function Find-Acer {
    $found = @()
    $gpus = [NvI2C]::Gpus()
    for ($gi = 0; $gi -lt $gpus.Length; $gi++) {
        if ($Gpu -ge 0 -and $gi -ne $Gpu) { continue }
        $g = $gpus[$gi]
        $out = [NvI2C]::Outputs($g)
        $ids = [NvI2C]::DisplayIds($g)
        Write-Host ("GPU{0}: connectedOutputs=0x{1:X8}  displayIds=[{2}]" -f $gi, $out, (($ids | ForEach-Object { '0x{0:X8}' -f $_ }) -join ', '))
        $cands = @()
        if ($Mask) { $cands += [Convert]::ToUInt32($Mask, 16) }
        else {
            for ($b = 0; $b -lt 32; $b++) { if ($out -band (1 -shl $b)) { $cands += [uint32](1 -shl $b) } }
            $cands += $ids
        }
        foreach ($m in $cands) {
            $e = Read-Edid $g $m
            if ($null -eq $e) { Write-Host ("  mask 0x{0:X8}: EDID read failed" -f $m); continue }
            $mfg = Hex $e[8..11]
            $isAcer = ($e[8] -eq 0x04 -and $e[9] -eq 0x72 -and $e[10] -eq 0x31 -and $e[11] -eq 0x08)
            Write-Host ("  mask 0x{0:X8}: EDID[8..11]={1} {2}" -f $m, $mfg, $(if ($isAcer) { '<== Acer XB273U GX' } else { '' }))
            if ($isAcer) { $found += [pscustomobject]@{ Gpu = $g; GpuIndex = $gi; Mask = $m } }
        }
    }
    return $found
}

[NvI2C]::Init()
if ($Mode -eq 'dump' -and $Mask) {
    # Scaler already halted in ISP mode serves no valid EDID; trust the mask verified earlier by 'list'.
    $gi = [Math]::Max($Gpu, 0)
    $acer = @([pscustomobject]@{ Gpu = [NvI2C]::Gpus()[$gi]; GpuIndex = $gi; Mask = [Convert]::ToUInt32($Mask, 16) })
} else { $acer = @(Find-Acer) }
if ($Mode -eq 'list') { if (-not $acer) { Write-Host 'Acer not found.' }; return }
if (-not $acer) { throw 'Acer not found; run list first.' }
$t = $acer[0]; $g = $t.Gpu; $m = $t.Mask
Write-Host ("Using GPU{0} mask 0x{1:X8}" -f $t.GpuIndex, $m)

if ($Mode -eq 'probe') {
    # READ-ONLY: nothing is written to 0x94 (only the register-pointer byte of each read).
    foreach ($reg in 0x60..0x6F) {
        $b = New-Object byte[] 1
        $r = [NvI2C]::Read($g, $m, 0x94, [byte]$reg, $b, 1)
        if ($r -eq 0) { Write-Host ("  0x94 reg 0x{0:X2} = 0x{1:X2}" -f $reg, $b[0]) }
        else { Write-Host ("  0x94 reg 0x{0:X2}: no ack / error {1}" -f $reg, $r) }
    }
    return
}

if ($Mode -eq 'dump') {
    if (-not $IUnderstand) { throw 'dump enters ISP mode (monitor will freeze until power-cycled). Re-run with -IUnderstand.' }
    if (-not [NvI2C]::EnterIsp($g, $m)) { throw 'ISP enter failed: 0x6F bit7 not set' }
    Write-Host 'ISP mode entered.'
    $id = [NvI2C]::JedecId($g, $m)
    Write-Host ("JEDEC ID: {0}" -f (Hex $id))
    if ($id[2] -lt 16 -or $id[2] -gt 25) { throw ("Implausible capacity byte 0x{0:X2}; aborting." -f $id[2]) }
    $size = 1 -shl $id[2]
    Write-Host ("Flash size: {0} bytes ({1} KiB)" -f $size, ($size / 1024))
    $block = 256
    $dumps = @()
    foreach ($pass in 1, 2) {
        $buf = New-Object byte[] $size
        $sw = [Diagnostics.Stopwatch]::StartNew()
        for ($a = 0; $a -lt $size; $a += $block) {
            [NvI2C]::ReadFlash($g, $m, $a, $buf, $a, $block)
            if (($a % 0x10000) -eq 0) { Write-Host ("pass {0}: 0x{1:X6} / 0x{2:X6}  {3:N0}s" -f $pass, $a, $size, $sw.Elapsed.TotalSeconds) }
        }
        $f = Join-Path $OutDir ("xb273ugx_flash_pass{0}.bin" -f $pass)
        [IO.File]::WriteAllBytes($f, $buf)
        Write-Host ("Pass {0} written: {1}  SHA256={2}  ({3:N0}s)" -f $pass, $f, (Get-FileHash $f -Algorithm SHA256).Hash, $sw.Elapsed.TotalSeconds)
        $dumps += , $buf
    }
    $h1 = (Get-FileHash (Join-Path $OutDir 'xb273ugx_flash_pass1.bin')).Hash
    $h2 = (Get-FileHash (Join-Path $OutDir 'xb273ugx_flash_pass2.bin')).Hash
    if ($h1 -eq $h2) { Write-Host 'Both passes IDENTICAL.' } else { Write-Host 'WARNING: passes differ!' }
    Write-Host 'Done. Unplug the monitor power cord and plug it back in to exit ISP.'
}
