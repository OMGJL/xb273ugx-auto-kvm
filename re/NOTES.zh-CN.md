# XB273U GX 固件逆向笔记

固件：`xb273ugx_flash_pass1.bin`，4 MiB。SHA256 `CB09BF5A…0E6C69E4E`。
主控 RTD2718Q，8051 架构，Keil C51 编译，按 64 KiB 分 bank。
地址写法 `bank:addr`，对应文件偏移 = bank*0x10000 + addr。
地址 0x0000–0x46FF 是 common 区，每个 bank 里都有一份。

## 工具（re/）
- `dis8051.py FW OFF CNT`：8051 反汇编器，会自动把 bank 跳板标成 `; -> bank:addr`
- `xref.py FW BANK:ADDR`：找调用方，包括同 bank 直接调用和经跳板的调用
- `callctx.py`：列出每个调用点前面几条指令，看参数怎么设
- `osdtext.py`、`isofind.py`、`strids.py`：OSD 文字解码、已知明文搜索、字符串 ID 对照表

## 跨 bank 调用
common 区里的跳板写法是 `MOV DPTR,#目标; LJMP stub`。stub = 0x085F + 0x13×k 时切到 bank k。
例：`0x0B02` → 3:F119，`0x0B6E` → 3:C3AF，`0x2776` → 8:FE6A。

## OSD
- 文字编码：`A–Z` = 0x19–0x32，`a–z` = 0x35–0x4E，空格 = 0x02，`-` = 0x08，`.` = 0x09，0xFF 是结尾。
- `2:DA1A GetString(R7 = ID, R5 = 值)`，跳转表在 `2:DA48`。值的文字表在 `2:D6D3`。
- 字符串 ID：0x31 = "USB Port Select"，0x84 = USB 的值（0 = B-Type，1 = C-Type），0x2A = Input，0x3E = 输入源的值（0 = HDMI1，1 = HDMI2，2 = DP，3 = DP ALT）。
- OSD 菜单代码在 bank 8。`2:E32D` 是画字符串的函数。各菜单项的值由 bank 8 约 0xA4DA 起的一串 case 准备好，再写到 `CE9C`（ID）和 `CE91/92`（值）。
- `D21E/D21F` 是当前正在调整的菜单项编号（输入源 = 0x77，USB = 0x7D），`D206` 是调整中的临时值。

## 关键设置变量（XDATA，属于 CExx 用户设置结构）
| 地址 | 含义 |
|---|---|
| **`CE75`** | 当前输入源：0 = HDMI1，1 = HDMI2，2 = DP，3 = DP ALT（Type-C） |
| **`CEBD`** | USB Port Select：0 = B-Type，1 = C-Type。`2:EFE3` 会把它限制在 ≤1 |

## 延时命令队列（bank 3）
- 队列在 XDATA `D2AC`，18 个槽位，每项 3 字节（命令号 + 16 位时间）。
- `3:C3AF QueueAdd(R6:R7 = 延时, R5 = 命令号)`，跳板 `0x0B6E`。
- `3:F119 QueueCancel(R7 = 命令号)`，跳板 `0x0B02`。
- `3:CC44` 处的循环负责到期分发：命令号 < 0x14 交给 `D:B6EC`，< 0x23 交给 `3:A603`，其余交给 `3:A6F7`。
- 更正：之前推测"命令 0x31 是 USB"是**错的**。0x31 是 bank D 某个外设状态（经 0x73C9/0x73CA 寄存器口读取）触发的事件，和字符串 ID 相同只是巧合。

## USB 切换（已经确认）
**延时命令 0x12** 会走到 `D:B6EC` 的跳转表第 17 项，也就是 `D:B809`：
1. `FE0B = (CEBD == 0) ? 1 : 0`（主控寄存器）。
2. 调用 `E:A18B`：通过 I2C 给从机 **0xAC（7 位 0x56）** 发两条报文：
   - `01 03 DA 0B 01`（模板在 `E:6281`，0x0BDA 是 Realtek 的 USB 厂商 ID）
   - `08 03 A8 [FE2E] [!CEBD]`（模板在 `E:6286`）
   - 发送函数是 `0:03F7`，之后用 `3:D75E` 读回或确认。
3. 如果失败，等 0x1F4 后重试（`D:B81D`）。

PC 上能看到这颗 hub：`USB\VID_0BDA&PID_5411`（USB 2.0）和 `PID_0411`（USB 3.0），是 **Realtek RTS5411**。

`CEBD` 的其他使用者：
- `8:E2BA`：开机或整体应用设置时，执行同样的 FE0B 加 E:A18B。
- `9:BEDC`：菜单调整 USB 时，用 D206 更新 CEBD。
- `E:A1D0`：在 A18B 里面。
- `E:B6A6`：在别的分支里按 CEBD 的值走不同路径（还没细看）。

## 输入源切换
**`8:FE6A SetInput(R7 = 输入源)`**，跳板 `0x2776`：
- 先 `CE75 = R7`，调用 3:F6A4，再用 `8:FEF6(R7)` 算出 R5，最后 `LJMP E:D634`（跳板 `0x2A16`）真正切换。
- 调用方：`9:C1DB`、`9:C9C0`（菜单的两条路径），`9:802B`（用 CE75 重新应用当前输入源）。
- `E:6521` 不经过 SetInput，直接调用 `E:D634`，可能是开机恢复或 Auto Source，还没确认。

## 改固件的思路（还没实施，也没写进任何文件）
在 SetInput 里，`CE75 = R7` 之后插入：
```
CEBD = (R7 == 3) ? 1 : 0        ; DP ALT → C-Type，其余 → B-Type
QueueAdd(delay = 小值, cmd = 0x12)   ; LCALL 0B6E，R5 = 12h
```
这样就复用固件原有的 USB 切换和重试逻辑。还需要确认：
1. bank 8 里有没有空闲空间放这段代码（找连续的 FF 或 00）。
2. 固件有没有对各 bank 做校验和或 CRC，启动时会不会检查。
3. `E:6521` 这类绕过 SetInput 的切换路径要不要也处理。
4. 刷写需要擦除和编程 SPI flash，超出了 HANDOVER 里"只读"的安全红线，必须由用户另外明确决定，而且要先确认有可靠的恢复手段。

## Settings EEPROM（2026-12-12 查明）
- 用户设置不在 SPI flash 里，而在 I2C EEPROM（从机 0xA0，24C04/08/16 寻址方式，16 字节页）。
  - 写：`0:005E`；读：`0:DB3B`（跳板 `0x271C`）。参数：R6:R7 = EEPROM 地址，R3:R2:R1 = generic 指针，R4:R5 = 长度。
- 已用区域（都在 bank 2 的 F0xx–FExx 里设置）：
  - 0x000–0x001：魔数（6C 6D）
  - 0x002–0x010：D5D7 块
  - 0x013–0x04A：主设置块 CE9E–CED5（含 CEBD），默认值在 2:D853，读入后由 2:ED50 做范围检查
  - 0x04B + 6x（x 最大 7）：CE7A 块，用到 0x07A；0x05D 那 6 字节是同一区域
  - 0x07B–0x092：CE80、CE83、CE1E+3x
  - 0x093–0x15A：4 个画面模式块，各 0x32 字节
  - 0x15B–0x16C：CE74 块（6x3）
  - 0x16D–0x188、0x189–0x18B、0x18C–0x19C（bank D 的 D563 块）
  - 0x19D + 6x（x 最大 13）：到 0x1EF
- **0x1F0–0x1FF 没有任何代码访问**，auto-KVM 补丁用 0x1F0–0x1F3。
- 菜单切换输入时，在调用 SetInput **之前**就已经写好 CE75，所以 SetInput 里拿不到旧输入。
- SetInput 跳到 E:D634 时：R7 = 3:F6A4 的返回值（由 CEC3 决定的显示模式），R5 = 端口号；**R7 不是输入源**。

## auto-KVM 补丁（re/mkpatch.py，测试 re/test_autokvm.py）
每个输入记住自己的 USB Port Select。没设过的输入用默认值：DP ALT 用 C，其余用 B。
- 9:BF01 → 9:FF00：菜单改 USB 时，先照常切换（E:A18B），再写 EEPROM[0x1F0+CE75] = 0xA0|CEBD，返回 A18B 的进位。
- 8:FE84 → 8:FF00：SetInput 里读出 EEPROM[0x1F0+CE75] 作为 CEBD；值无效就用默认；值变了才 QueueAdd(100 ms, 命令 0x12)。
- 涉及扇区：0x9F000、0x8F000、0x9B000（按这个顺序刷，先放代码，再改挂钩）。
