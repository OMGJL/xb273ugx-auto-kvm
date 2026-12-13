[English](README.md) | **中文**

# xb273ugx-auto-kvm：让宏碁 Predator XB273U GX 的 USB 集线器跟着输入源自动切换

宏碁（Acer）Predator XB273U GX 这台显示器里自带一个 USB 集线器（USB hub）。这个USB Hub 在 屏幕菜单（OSD）里可以手动选择支持通过USB-B或者USB-C作为输入端。
但显示器自己从来不会去切换。
每次你把画面从 DisplayPort 切到 USB-C（DP Alt mode），都要打开屏幕菜单，
手动去改一遍“USB Port Select”，每一次都要这样。宏碁自带的“模式”（Modes）也不会保存输入源和 USB 的选择，
明明有支持KVM的硬件，但固件里没有相关功能，令人难过。

这个项目修改了显示器自己的固件（firmware），让**每个输入源都记住它自己的 USB Port Select 设置**：

- 你切换到某个输入源的时候，显示器会自动把 USB 集线器切到你上次给这个输入源选的那一边。
- 想给某个输入源指定一边，只需要先切到这个输入源，然后像平时一样在菜单里改一次“USB Port Select”。
  显示器会记住这个选择，拔掉电源以后也不会忘。
- 如果某个输入源你从来没有设过，就用一个合理的默认值：**DP ALT（USB-C）用 C-Type，其他所有输入源都用 B-Type。**
  所以就算什么都不设，切到 USB-C 时键盘鼠标也会跟过去，切回 DP 或者 HDMI 时它们又会回到 USB-B 那台电脑。

另外，这个补丁还加了一个**一键切换输入源**的功能：

- 在没有打开任何屏幕菜单的时候，按一下**离摇杆最近的那个功能键**（电源键下面三个小按键里的第三个），
  显示器就会直接从 DisplayPort 切到 USB-C（DP ALT），或者从 USB-C 切回 DisplayPort。如果当前是 HDMI，就切到 DisplayPort。
  USB 集线器会像上面说的那样跟着输入源走，所以按一下，屏幕、键盘和鼠标就一起换到另一台电脑上了。
- 不打补丁的话，这个键只会弹出一个小的快捷菜单，想切一次输入源得按五下。
- 如果菜单是打开的，这个键还是原来的作用。其他按键也完全没有变化。
- 这个键在哪两个输入源之间切换，是很容易改的，请看[修改热键在哪两个输入源之间切换](#修改热键在哪两个输入源之间切换)。

装好补丁以后，你的电脑上不需要运行任何程序，所有事情都由显示器自己完成。

安装补丁只需要一台装着英伟达（NVIDIA）显卡的 Windows 电脑，通过平常用的视频线来写入。
你不需要拆开显示器，也不需要任何额外的硬件。

---

## 免责声明：

- 本文绝大部分文字都是Claude Opus 5.5 （Medium）写的，我只做过少量修改。
- **这个补丁只在我自己的这一台显示器上测试过。** 
  我不清楚宏碁有没有给 XB273U GX 出过多个硬件版本或者固件版本（revision）。别的版本可能用的是不一样的固件，
  脚本会非常仔细地检查固件，只要固件和这里描述的不是逐字节完全一致，
  脚本就会拒绝写入任何东西。但刷固件可能变砖，风险自行承担与我无关。
- 刷写固件本身就有风险。如果在写入 flash 的过程中停电了或者显示线断连，显示器可能变砖，小心再小心。
  到那一步，唯一的办法就是拆开显示器，用一个 SPI 编程器（SPI programmer）直接重写闪存芯片，
  比如带 SOIC-8 夹子的 CH341A。所以起码记得自己Dump并备份固件。

- 这个项目和宏碁、瑞昱（Realtek）都没有任何关系。

---

## 测试用的显示器的具体信息

| 项目                                          | 内容                                                                          |
| ------------------------------------------- | --------------------------------------------------------------------------- |
| 显示器                                         | 宏碁 Predator XB273U GX（27 英寸，2560x1440，240 Hz）                               |
| 扩展显示识别数据（EDID）里的厂商代码和产品代码                   | `ACR` / `0x0831`（EDID 的第 8 到第 11 字节是 `04 72 31 08`）                         |
| EDID 里的生产日期                                 | 2021 年第 48 周                                                                |
| 固件版本（固件里自带的文字）                              | `Model:XB273UGX  Chips:RTD2718Q  Date:20210806  Version:0.08`               |
| 固件代码区的 SHA256（闪存地址 `0x000000` 到 `0x0EFFFF`） | `8EBB186E65015FF9054F4E4537C668D2FE4220041CE87BF3D0915E050F28A818`          |
| 主控芯片（scaler）                                | 瑞昱 RTD2718Q（里面是一个 8051 单片机）                                                 |
| 面板（panel）                                   | 友达（AU Optronics）M270DAN08.0                                                 |
| SPI 闪存芯片（SPI flash）                         | 旺宏（Macronix），JEDEC ID 是 `C2 20 16`（4 MiB）                                   |
| 存设置用的芯片                                     | 一颗独立的 I2C EEPROM，地址是 `0xA0`                                                 |
| USB 集线器芯片                                   | 瑞昱 RTS5411（Windows 里显示为 `USB\VID_0BDA&PID_5411` 和 `USB\VID_0BDA&PID_0411`）  |
| 用的电脑                                        | Windows 11，英伟达 GeForce RTX 4070，一根 DisplayPort 线加一根 HDMI 线，普通用户账号（不需要管理员权限） |

脚本会通过校验值（checksum）自动识别你的固件，你不需要手动去查任何东西。

---

## 你需要准备什么

1. **一台一模一样的显示器**，也就是宏碁 Predator XB273U GX。
2. **一台装着英伟达显卡的 Windows 10 或 Windows 11 电脑。** 脚本是通过英伟达驱动的接口（NVAPI）和显示器通信的，
   所以 AMD 显卡和英特尔核显都用不了这些脚本。
3. **一根 DisplayPort 线，从英伟达显卡直接连到显示器。** 中间不要接转接头、扩展坞或者 KVM 切换器。
4. **建议再接一根 HDMI 线，也是从同一块英伟达显卡连到显示器。** 这是通往显示器编程接口的第二条路。
   如果 DisplayPort 这条路哪天出了问题，你还可以改用 HDMI。
5. **PowerShell 7**（命令是 `pwsh`）。Windows 自带的是旧的“Windows PowerShell 5.1”，那是另一个程序。
   你可以从微软商店安装 PowerShell 7，也可以运行 `winget install Microsoft.PowerShell` 来安装。
   这份说明里的每一条命令都要用 `pwsh` 来运行，不要用 `powershell`。
6. **Python 3.8 或者更新的版本。** 只有可选的检查步骤（第 4 步和第 5 步）才需要它，刷写本身不需要。
7. **可选，只在最坏的情况下才用得到：** 一个 SPI 闪存编程器，比如带 SOIC-8 夹子的 CH341A。
   只有在显示器完全坏掉、必须直接重写闪存芯片的时候，你才需要它。

---

## 仓库里的文件

| 文件                                         | 是什么                                                                                                  |
| ------------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| `tools/nvisp.ps1`                          | 主要的工具。它负责找到显示器、从显示器读取信息、以及写入固件扇区（sector）。里面内置了很多安全检查（详见文件开头的注释）。                                     |
| `tools/nvi2c.ps1`                          | 一个只读的工具，用来把显示器闪存芯片的全部 4 MiB 内容完整备份下来。                                                                |
| `firmware/stock_code.bin`                  | 宏碁原版固件 0.08，只包含代码区（`0x000000` 到 `0x0EFFFF`，983040 字节）。                                               |
| `firmware/autokvm_code.bin`                | 同一个代码区，打上了自动切换补丁和一键切换输入源（DP 和 DP ALT 之间）的补丁。写进显示器的就是它。                                                                          |
| `firmware/autokvm_nohotkey_code.bin`       | 旧版补丁：只有自动切换 USB，没有一键切换输入源。只有当你以前装过这个旧版，或者你不想要这个热键（hotkey）的时候，才需要用到它。 |
| `firmware/autokvm_patch.txt`               | 纯文本格式的补丁：列出了每一个改动的字节，包括它的地址、原来的值和新的值。                                                                |
| `firmware/SHA256SUMS.txt`                  | 上面三个 `.bin` 文件的 SHA256 校验值。                                                                          |
| `patch/mkpatch.py`                         | 用原版固件生成 `autokvm_code.bin` 的脚本。你可以用它来确认这个文件真的只是原版固件加上补丁，没有别的改动。热键在哪两个输入源之间切换，就写在这个文件的开头。                                      |
| `patch/emu8051.py`、`patch/test_autokvm.py`、`patch/test_hotkey.py` | 一个小型的 8051 模拟器（emulator），和两个测试脚本。测试脚本会在模拟器里运行打过补丁的固件代码，并且和原版固件对比，检查它的行为对不对。                                    |
| `re/`                                      | 逆向工程（reverse engineering）用的工具，比如反汇编器（disassembler）和交叉引用查找工具，以及我的中文笔记（`re/NOTES.zh-CN.md`）。安装补丁用不到它们。 |

**为什么仓库里没有完整的 4 MiB 固件镜像：** 闪存芯片的最后一部分存着每台显示器各自独有的数据：
看起来是 HDCP 密钥（用于版权保护的授权机密）的数据，以及存在 EDID 里的序列号。把这些公开出去既是违法的，
也会暴露我这台显示器的身份。代码区（`0x000000` 到 `0x0EFFFF`）里没有这些东西，而补丁也只改动代码区。
**出于同样的原因，你也千万不要把你自己的完整备份上传到任何地方。**

---

## 一步一步安装

请按顺序做，不要跳过任何检查。只要某一步输出的内容和这里描述的不一样，就停下来，不要继续往下做。

### 第 0 步：下载仓库，在仓库文件夹里打开 PowerShell 7

下载这个仓库（在 GitHub 上点绿色的“Code”按钮，再点“Download ZIP”，然后解压），或者用 git 克隆（clone）下来。
打开 PowerShell 7，进入这个文件夹，比如：

```powershell
cd C:\path\to\xb273ugx-auto-kvm
```

下面所有的命令都要在这个文件夹里运行。每条命令都以 `pwsh -NoProfile -ExecutionPolicy Bypass -File` 开头，
这样就算 Windows 平时会拦截从网上下载的脚本，脚本也能在一个干净的 PowerShell 7 环境里正常运行。

在做这些操作的时候，请先关掉所有会通过 DDC/CI 和显示器通信的软件，比如显示器控制软件或者调亮度的小工具，
免得它们产生干扰。

### 第 1 步：找到显示器（只读，安全）

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 list
```

这一步只会读取显示器的 EDID。在我的电脑上，DisplayPort 和 HDMI 都接着的时候，它输出的是：

```
GPU0: connectedOutputs=0x00000300 displayIds=[0x80061083, 0x80061082]
  mask 0x00000100: EDID[8..11]=04 72 31 08 <== Acer XB273U GX
  mask 0x00000200: EDID[8..11]=04 72 31 08 <== Acer XB273U GX
```

每一行以 `<== Acer XB273U GX` 结尾的，都代表一根连到这台显示器的线。这一行里的 `mask` 值，
就是后面几步要填在 `-Mask` 后面的参数。在我的电脑上，`0x00000200` 是 DisplayPort，`0x00000100` 是 HDMI，
你的数字可能不一样。想知道哪个 mask 对应哪根线，可以先拔掉一根线，再运行一次 `list`，看看哪一行不见了。

请把 DisplayPort 那个 mask 记下来。下面的命令里我都写成 `0x200`，你要换成你自己的值。

如果没有任何一行写着 `Acer XB273U GX`，就停下来。这说明显示器没有接在英伟达显卡上，或者它是别的型号。

### 第 2 步：确认编程接口有回应（只读，安全）

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 probe -Mask 0x200
```

正常的输出是：

```
  dev 0xA0: ACK  ...
  dev 0x6E: ACK  ...
  dev 0x94: ACK  00 00 00 00
  dev 0x22: no ack (-1)  00 00 00 00
```

最重要的是 `dev 0x94: ACK` 这一行。地址 `0x94` 是主控芯片的编程接口，瑞昱把它叫做在线编程（ISP，in-system programming）。
如果这一行显示的是 `no ack`，就停下来。

如果你也接了 HDMI，就用 HDMI 的 mask 再运行一次同样的命令，它也应该显示 `dev 0x94: ACK`。
这样你就知道 HDMI 可以作为备用的路了。

### 第 3 步：给你自己的显示器做一个完整备份（强烈建议）

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvi2c.ps1 dump -IUnderstand -Mask 0x200
```

运行以后会发生这些事情：

- 脚本会让主控芯片进入编程模式。**画面会定住，显示器的按键也不再有反应，这是正常的。**
  你的电脑还在正常运行，你可以用另一块屏幕，或者就等着它跑完。
- 脚本会把整个 4 MiB 的闪存芯片读两遍。每一遍大约需要 5 分半钟，所以总共大约 11 分钟。
- 脚本会保存 `tools\xb273ugx_flash_pass1.bin` 和 `tools\xb273ugx_flash_pass2.bin` 两个文件，
  并且检查这两个文件是不是完全一样。最后几行必须显示 `Both passes IDENTICAL.`
- 跑完以后，**拔掉显示器的电源线，等 5 秒钟，再插回去。** 这是退出编程模式的唯一办法。之后显示器会正常开机。

请把这两个备份文件复制到一个安全的地方，比如一个 U 盘。这份备份是你这台显示器闪存里原本的全部内容，
包括它自己的 HDCP 密钥。如果以后要用 SPI 编程器把这台显示器完整地恢复原样，只有这份备份能做到。
**请自己保管好，千万不要上传。**

### 第 4 步：确认你的固件就是这个补丁针对的那个版本（安全）

如果你在第 3 步做了备份，就运行：

```powershell
python .\patch\mkpatch.py .\tools\xb273ugx_flash_pass1.bin .\tools\my_autokvm_full.bin
```

它必须输出 `BASE code area: stock firmware 0.08 (2021-08-06)`，以及
`OUT code area SHA256 CD89A034A4E5076E17B4237E63194444F55B98C17B2DC0239F3FE23DC7C6F37E`。
如果它输出的是 `is not the known stock firmware`，**就停下来。这说明你的显示器用的是别的固件，绝对不能把这个补丁写进去。**
（生成出来的 `my_autokvm_full.bin` 后面用不到，而且里面有你的 HDCP 密钥，请把它删掉。）

如果你跳过了第 3 步，也可以直接在显示器上检查固件。这一步同样会让画面定住，直到你拔掉电源为止：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 info -Mask 0x200 -IUnderstand
```

正常的输出是：

```
ISP mode entered.
JEDEC  : C22016
Status : 0xFC  (SRWD=1 QE=1 BP3..0=15 WEL=0 WIP=0)
Config : 0x00
Computing the hardware CRC of the code area 0x000000-0x0EFFFF (a few seconds)...
Code area HW CRC-8 = 0x7E  ->  stock firmware 0.08 (2021-08-06)
```

JEDEC 那一行必须是 `C22016`，最后一行必须写着 `stock firmware 0.08`。如果最后一行写的是 `UNKNOWN`，就停下来。
如果最后一行写的是 `stock 0.08 + auto-KVM patch`（CRC 是 `0x95`；原版是 `0x7E`），说明你以前已经装过不带热键的旧版。
那就不要做第 6 步，改为按照[从不带热键的旧版升级](#从不带热键的旧版升级)那一节来做。
做完以后，拔掉电源线，等 5 秒钟，再插回去。

这个检查用的是一个 8 位的校验值（CRC-8），所以没有第 4 步里用完整备份做的检查那么可靠。
不过下面的刷写步骤在擦除任何东西之前，还会再逐字节检查一遍：它要改的那四个扇区里，必须是一字不差的原版数据。

### 第 5 步：可选，运行模拟器测试（安全，不会碰显示器）

```powershell
python .\patch\test_autokvm.py .\firmware\stock_code.bin .\firmware\autokvm_code.bin
```

这个测试会在一个小型的 8051 模拟器里运行打过补丁的代码，模拟一整套典型的使用过程，包括切换输入源和修改 USB 设置。
最后一行必须是 `ALL PASS`。然后再测试热键：

```powershell
python .\patch\test_hotkey.py .\firmware\stock_code.bin .\firmware\autokvm_code.bin
```

这个测试会在原版固件和打过补丁的固件上，把每一个按键在每一种情况下都按一遍（菜单开着或者关着、每一个输入源、显示器的每一种状态）。
对于热键，它会检查补丁做的事情，和你在原版菜单里手动选好输入源再按 OK 时做的事情是不是完全一样；
对于其他所有情况，它会检查行为是不是和原版一模一样。最后一行必须是 `ALL PASS`。

你还可以确认 `autokvm_code.bin` 确实就是原版固件加上补丁：

```powershell
python .\patch\mkpatch.py .\firmware\stock_code.bin .\tools\check.bin
```

它必须输出 `OUT code area SHA256 CD89A034...F37E`，这和 `firmware\SHA256SUMS.txt` 里
`firmware\autokvm_code.bin` 的校验值是同一个。检查完以后可以把 `check.bin` 删掉。

### 第 6 步：把补丁写进显示器

开始之前：

- 显示器必须处于正常工作的状态。如果它还停在前面某一步的定住状态，先拔掉电源，等 5 秒钟，再插回去。
- 确保接下来几分钟里电脑不会进入睡眠，显示器的电源线也不会被拔掉。
- 脚本运行的时候，不要碰显示器的按键。

运行下面这条命令（它是一整行）：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 flashsector -Mask 0x200 -Backup .\firmware\stock_code.bin -Image .\firmware\autokvm_code.bin -Sector 0x9F000,0x8F000,0x97000,0x9B000 -IUnderstand
```

这条命令会做这些事情：

1. 它先通过 SHA256 检查两个文件是不是已知的镜像，并且检查打过补丁的镜像和原版相比，只在列出来的这四个扇区里有区别。
2. 它让主控芯片进入编程模式（画面会定住），然后读取闪存芯片的 ID（必须是 `C22016`）和状态寄存器（status register）。
3. 它从显示器里读出这四个扇区，检查每一个扇区是不是和原版逐字节完全一致。只要有一个不一致，它就会在擦除之前停下来。
4. 这颗闪存芯片出厂时打开了写保护（状态寄存器的值是 `0xFC`）。脚本会把写保护关掉（改成 `0xC0`），并且检查有没有改成功。
5. 它按照给定的顺序，一个扇区一个扇区地擦除再重写。顺序是有讲究的：先写放新代码的扇区（先 `0x9F000`，
   再 `0x8F000`，后者里面既有新代码，也有切换输入源的挂钩），最后才写那两个会跳进新代码的挂钩（hook）所在的扇区
   （`0x97000` 和 `0x9B000`）。每写完一个扇区，它都会把整个扇区读回来，逐字节比对，
   还会让主控芯片用硬件再算一遍这个扇区的循环冗余校验（CRC）。
6. 全部都对上以后，它会把写保护重新打开（改回 `0xFC`）。

正常的输出是：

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

看到 `ALL SECTORS WRITTEN AND VERIFIED` 以后，拔掉显示器的电源线，等 5 秒钟，再插回去。

如果你看到的是 `VERIFY FAILED`，或者在开始擦除以后出现了任何错误，**不要拔显示器的电源**，
先去看下面“出问题了怎么办”那一节。

### 第 7 步：确认补丁生效了

1. 显示器能正常开机，屏幕菜单也能正常打开。
2. 用 USB-C（DP 替代模式）接上一台电脑，然后把输入源切过去。插在显示器集线器上的键盘和鼠标应该会跟着切到这台电脑，
   菜单里的“USB Port Select”应该显示 C-Type。
3. 再切回 DisplayPort。键盘和鼠标应该回到 USB-B 那台电脑（显示 B-Type）。
4. 测试记忆功能：停在 DisplayPort 的时候，在菜单里把“USB Port Select”改成 C-Type。切到别的输入源，再切回 DisplayPort，
   它应该还是 C-Type。然后拔掉电源，再插回去，切到别的输入源再切回来，它应该还记得。
   （测试完以后，再把它改成你真正想要的设置。）
5. 测试热键：关掉所有菜单，按一下离摇杆最近的那个功能键。输入源应该从 DisplayPort 切到 USB-C（或者反过来），
   USB 集线器也应该跟着切过去。菜单打开的时候按同一个键，它应该还是原来的作用。

热键有几件事做不到。这是因为固件只允许补丁在特定的地方插进去，并不是程序出错：

- 刚切换完输入源的头几秒钟里，屏幕右上角会显示新输入源的名字（比如 `DP Alt`）。这段时间固件会忽略所有按键，包括这个热键。
  等那个名字消失、显示器开始搜索信号以后，热键就又能用了。就算屏幕是黑的，或者显示着“No Signal”，也能用。
- 如果显示器已经进入了省电模式（屏幕熄灭了），按第一下只会把它唤醒，这和原来一样。唤醒以后再按一下才会切换。
- 在画中画或者分屏（PIP/PBP）模式下，热键是关掉的，这个键还是原来的作用。

---

## 从不带热键的旧版升级

如果你在热键功能出来之前就装过这个补丁（第 4 步的 `info` 显示 `stock 0.08 + auto-KVM patch`，CRC 是 `0x95`），
那只需要改两个扇区。先做第 1 步和第 2 步，然后运行下面这条命令（它是一整行）：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 flashsector -Mask 0x200 -Backup .\firmware\autokvm_nohotkey_code.bin -Image .\firmware\autokvm_code.bin -Sector 0x9F000,0x97000 -IUnderstand
```

最后必须显示 `ALL SECTORS WRITTEN AND VERIFIED`，其中 `0x09F000` 的硬件 CRC 是 `0xA0`，`0x097000` 的硬件 CRC 是 `0x54`。
然后拔掉电源，等 5 秒钟，再插回去，再按第 7 步检查一遍。

---

## 修改热键在哪两个输入源之间切换

这两个输入源就是 `patch/mkpatch.py` 开头的两个数字：

```python
HOTKEY_ENABLED = True
HOTKEY_A = 2
HOTKEY_B = 3
```

输入源的编号是：

| 编号 | 输入源 |
|---|---|
| `0` | HDMI 1 |
| `1` | HDMI 2 |
| `2` | DisplayPort（DP） |
| `3` | USB-C（DP ALT） |

规则是：**如果当前的输入源是 `HOTKEY_A`，按键就切到 `HOTKEY_B`；如果当前是别的任何一个输入源，按键就切到 `HOTKEY_A`。**
`HOTKEY_A` 和 `HOTKEY_B` 不能是同一个数字。

热键只负责选择**画面**用哪个输入源。**USB 集线器**连到哪台电脑，还是按照开头说的那样，由每个输入源各自记住：
先切到某个输入源，在屏幕菜单里改一次“USB Port Select”，以后只要切到这个输入源，集线器就会跟着过去。
所以“画面输入源 + USB 那一边”的任何组合都能做到。举几个例子：

| 你想要的效果 | `HOTKEY_A` | `HOTKEY_B` | 需要在菜单里设一次的 USB 选项 |
|---|---|---|---|
| DP + USB-B 和 USB-C + USB-C 之间切换（默认） | `2` | `3` | 不用设，这就是默认值 |
| USB-C + USB-C 和 HDMI 1 + USB-B 之间切换 | `3` | `0` | 不用设，这就是默认值 |
| DP + USB-B 和 HDMI 1 + USB-C 之间切换 | `2` | `0` | 切到 HDMI 1，把“USB Port Select”设成 C-Type |
| HDMI 1 + USB-B 和 HDMI 2 + USB-C 之间切换 | `0` | `1` | 切到 HDMI 2，把“USB Port Select”设成 C-Type |
| DP + USB-C 和 HDMI 1 + USB-B 之间切换 | `2` | `0` | 切到 DP，把“USB Port Select”设成 C-Type |
| 完全不要热键 | 把 `HOTKEY_ENABLED` 设成 `False` | | |

自己编译并安装一个新版本的步骤如下（这里用 `HOTKEY_A = 3`、`HOTKEY_B = 0` 举例，你要换成你自己的数字）：

1. 在 `patch/mkpatch.py` 里改好这两个数字，然后保存。
2. 生成新的代码区：

   ```powershell
   python .\patch\mkpatch.py .\firmware\stock_code.bin .\firmware\my_code.bin
   ```

   它会输出一行 `OUT code area SHA256 ...`，在这一行下面，还会输出一行以 `'` 开头、包含这个 SHA256 的文字。
3. 测试一下。命令最后要带上同样的两个数字。两条命令的最后一行都必须是 `ALL PASS`：

   ```powershell
   python .\patch\test_hotkey.py .\firmware\stock_code.bin .\firmware\my_code.bin 3 0
   python .\patch\test_autokvm.py .\firmware\stock_code.bin .\firmware\my_code.bin
   ```

4. 告诉刷写工具这个新文件是可以写的。用文本编辑器打开 `tools/nvisp.ps1`，找到以 `$KnownCode = @{` 开头的那一段，
   把第 2 步里 `mkpatch.py` 输出的那一行，作为新的一行粘贴到这一段里面（放在结尾的 `}` 前面），然后保存。
   如果不做这一步，`nvisp.ps1` 会拒绝这个文件，这是故意这样设计的。
5. 刷写。`-Backup` 必须是显示器里现在装着的那个文件：

   - 如果显示器里现在是这个仓库的默认补丁（`firmware\autokvm_code.bin`），那只有存这两个数字的那个扇区会变：

     ```powershell
     pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 flashsector -Mask 0x200 -Backup .\firmware\autokvm_code.bin -Image .\firmware\my_code.bin -Sector 0x9F000 -IUnderstand
     ```

   - 如果显示器里还是原版固件，就按第 6 步来做，只是把 `autokvm_code.bin` 换成 `-Image .\firmware\my_code.bin`
     （还是同样的四个扇区，同样的顺序）。
   - 如果你把 `HOTKEY_ENABLED` 设成了 `False`，就用 `-Sector 0x97000,0x9F000`（先改挂钩，再改它要跳进去的代码）。

   如果 `nvisp.ps1` 显示某个扇区 `equals backup=False equals target=False`，说明 `-Backup` 填的文件和显示器里装的不一样。
   这时候还什么都没有写进去，请找到正确的 `-Backup` 文件，再运行一次。
6. 拔掉电源，等 5 秒钟，再插回去，然后试一下这个键。

请留好 `my_code.bin`（还有你加进 `nvisp.ps1` 的那一行），下次再改的时候，它就是 `-Backup` 要用的文件。

---

## 怎么把补丁去掉

下面这条命令会把原版的字节写回同样的四个扇区。注意，和第 6 步相比，`-Backup` 和 `-Image` 两个文件对调了，
扇区的顺序也反过来了，这样就会先去掉挂钩，再去掉挂钩要跳进去的那段代码：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\nvisp.ps1 flashsector -Mask 0x200 -Backup .\firmware\autokvm_code.bin -Image .\firmware\stock_code.bin -Sector 0x9B000,0x97000,0x8F000,0x9F000 -IUnderstand
```

如果你装的是自己编译的版本，就把 `-Backup` 换成你自己的文件。如果只想去掉热键、保留自动切换 USB 的功能，
就改用 `-Image .\firmware\autokvm_nohotkey_code.bin -Sector 0x97000,0x9F000`。

做完以后，拔掉电源再插回去。补丁在存设置用的 EEPROM 里给每个输入源存了一个字节（地址 `0x1F0` 到 `0x1F3`），
这四个字节会留在那里。不过原版固件从来不读它们，所以不会有任何影响。

---

## 出问题了怎么办

| 发生了什么                                           | 应该怎么做                                                                                                                                  |
| ----------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| 在“erasing”（擦除）出现**之前**，脚本就说显示器或者文件不认识，或者某项检查没通过 | 什么都没有写进去。如果画面定住了，拔掉电源再插回去就好。不要想办法强行写入。                                                                                                 |
| 在开始“erasing”**之后**，出现了 `VERIFY FAILED`、报错或者脚本崩溃 | **不要拔显示器的电源。** 它这时还在编程模式里，而编程模式是由芯片硬件处理的，不依赖固件。把刚才那条 `flashsector` 命令原样再运行一次。已经写对的扇区会被跳过，其他的扇区会重新写。                                    |
| 刷写过程中电脑死机了，或者线被拔了                               | 拔掉显示器电源再插回去，然后运行 `list` 和 `probe`。编程模式是由硬件处理的，所以就算固件坏了，`0x94` 应该也还能回应（这种情况我没有实际测试过）。然后再运行一次同样的 `flashsector` 命令把它写完，或者运行去掉补丁的那条命令回到原版。 |
| DisplayPort 这条路不能用了                             | 改用 HDMI 线，以及第 1 步里找到的 HDMI 的 mask。                                                                                                     |
| 显示器开不了机，而且 `0x94` 在 DisplayPort 和 HDMI 上都没有回应   | 拆开显示器，用 SPI 编程器（CH341A 之类的）和**你在第 3 步做的完整备份**重写闪存芯片。如果没有这份备份，你就只能写回代码区，HDCP 密钥会缺失，受版权保护的视频就再也放不了了。                                     |

---

## 原理（给好奇的人，也给想手动操作的人）

### 怎么和显示器通信

DisplayPort 线和 HDMI 线里都有一条小小的 I2C 总线（也就是 DDC），平时用来传 EDID 和 DDC/CI 命令。
英伟达驱动允许程序通过 NVAPI（`NvAPI_I2CWrite` 和 `NvAPI_I2CRead`）在这条总线上直接收发原始的 I2C 数据。
这里有一个怪癖：在这套环境下，驱动会忽略“寄存器地址”（register address）这个字段。所以读寄存器的时候，
要先单独写 1 个字节（寄存器编号），再做一次普通的读取。

瑞昱主控芯片在 I2C 地址 `0x94`（7 位地址是 `0x4A`）上有一个硬件编程接口（ISP）。据我所知它是由芯片硬件处理的，
所以就算固件坏了，它应该也能继续工作（这种情况我没有实际测试过）。它的寄存器如下：

| 寄存器                                       | 含义                                                                                                         |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `0x6F`                                    | 控制寄存器。写 `0x80` 进入编程模式（这时 8051 会停下来）。写 `0x84` 开始计算 CRC，写 `0xA0` 开始写入一页。第 `0x40` 位表示正忙，第 `0x02` 位表示 CRC 算完了。 |
| `0x60`                                    | 命令设置：`(类型 << 5) \| (要写的字节数 << 3) \| (要读的字节数 << 1)`；把第 0 位置 1 就开始执行，执行完它会自动清零。类型 2 表示会读数据的命令，类型 3 表示会写数据的命令（芯片会自己先发一个写使能命令 WREN）。 |
| `0x61`                                    | SPI 操作码（opcode）                                                                                            |
| `0x64`、`0x65`、`0x66`                      | 地址的高、中、低三个字节，或者命令要用的数据字节                                                                                   |
| `0x67`、`0x68`、`0x69`                      | 命令的结果字节                                                                                                    |
| `0x62`、`0x63`、`0x6A`、`0x6B`、`0x6D`、`0x6E` | 给闪存芯片配置操作码。对这颗旺宏芯片，分别写 `06`、`50`、`03`、`0B`、`02`、`05`                                                       |
| `0x70`                                    | 数据端口：从这里读出闪存数据，或者把要写入的数据推进去                                                                                |
| `0x71`                                    | 要写入的长度减 1（写一整页 256 字节就填 `0xFF`）                                                                            |
| `0x72`、`0x73`、`0x74`                      | 计算 CRC 的结束地址                                                                                               |
| `0x75`                                    | CRC 的结果。它是一个 CRC-8，多项式是 `0x07`，初始值是 0，不做位反转，最后也不做异或。                                                       |

脚本里用到的操作顺序：

- **读 JEDEC ID：** `0x60=0x46`，`0x61=0x9F`，`0x60=0x47`，等 `0x60` 的第 0 位清零，然后读 `0x67` 到 `0x69`。
- **读状态寄存器：** `0x60=0x42`（类型 2，读 1 个字节），`0x61=0x05`，`0x60=0x43`，等它执行完，然后读 `0x67`。
- **写状态寄存器：** `0x60=0x68`（类型 3，写 1 个字节），`0x61=0x01`，`0x64=要写的值`，`0x60=0x69`，等它执行完。
- **读闪存：** `0x60=0x46`，`0x61=0x03`，把地址写进 `0x64` 到 `0x66`，`0x60=0x47`，等它执行完，然后从 `0x70` 读数据
  （每次 I2C 传输读 16 个字节）。
- **擦除一个 4 KiB 的扇区：** `0x60=0x78`（类型 3，写 3 个字节），`0x61=0x20`，把地址写进 `0x64` 到 `0x66`，
  `0x60=0x79`，然后等 `0x6F` 的第 `0x40` 位清零。
- **写入一页 256 字节：** `0x71=0xFF`，把地址写进 `0x64` 到 `0x66`，把 256 个字节写到 `0x70`
  （每次 I2C 传输写 16 个字节，每次都要以寄存器字节 `0x70` 开头），`0x6F=0xA0`，然后等 `0x6F` 的第 `0x40` 位清零。
- **硬件 CRC：** 把起始地址写进 `0x64` 到 `0x66`，把结束地址写进 `0x72` 到 `0x74`，`0x6F=0x84`，
  等 `0x6F` 的第 `0x02` 位变成 1，然后读 `0x75`。
- **退出编程模式：** 拔掉显示器的电源。

### 补丁本身

这个固件是用 Keil C51 给 8051 写的程序，按 64 KiB 分成多个存储体（bank）；闪存里的位置 = 存储体编号 x `0x10000` + 地址。
当前输入源存在外部数据存储器（XDATA）的 `CE75` 里（0 = HDMI1，1 = HDMI2，2 = DP，3 = DP ALT），
USB Port Select 存在 `CEBD` 里（0 = B-Type，1 = C-Type）。用户设置存在一颗独立的 I2C EEPROM 里，
固件用 `0:005E` 写它，用 `0:DB3B` 读它。我把固件用到的每一个 EEPROM 地址都查了一遍，发现从 `0x1F0` 到 `0x1FF`
这 16 个字节的一页从来没有被用过。所以补丁在 `0x1F0 + 输入源编号` 的位置给每个输入源存一个字节，
存的值是 `0xA0 | USB 选择`。如果读出来是别的值，就表示“从来没有设过”。

补丁一共有三个小挂钩，新代码都放在存储体末尾原本空着（全是 `FF`）的地方：

- **USB 菜单的挂钩**（`9:BF01` 跳到新代码 `9:FF00`）：你在菜单里修改 USB Port Select 的时候，
  固件先和原来一模一样地切换集线器（`E:A18B`），然后新代码再把这个值存进 EEPROM，记在当前输入源名下。
- **切换输入源的挂钩**（`8:FE84` 跳到新代码 `8:FF00`）：在固件的 SetInput 函数里，就在真正切换输入源之前，
  新代码会读出新输入源记下的值（没有记过就用默认值），把它放进 `CEBD`。只有当这个值和原来不一样的时候，
  新代码才会让固件自己的调度器去执行固件自带的“应用 USB 设置”命令（命令号 `0x12`，100 毫秒以后执行，失败了固件会自己重试）。
- **热键的挂钩**（`9:7F75` 是屏幕菜单主循环的第一条指令，它跳到新代码 `9:FF30`）：按键扫描程序每一圈都会往 `D221`
  里写一个值：刚按下的键写它的按键码，没有新按键就写 `0x0A`。离摇杆最近的那个功能键的按键码是 `7`。
  如果刚好按了这个键、没有打开任何菜单（`D21E:D21F` 是 0）、没有开分屏（`CEC3` 是 0），
  而且显示器的模式（mode）是 2（正在设置画面或者搜索信号）或者 3（正常运行），新代码就会执行和原版输入源菜单里按 OK
  时完全一样的调用（`9:C9A0` 到 `9:C9C6`：关掉菜单，把输入源写进 `CE75`，调用 SetInput，而 SetInput 又会触发上面那个 USB 挂钩）。
  然后它把这次按键标记成已经用掉（`D221 = 0x0A`），再让主循环照常往下跑。其他任何情况下，主循环都和原来一模一样。
  “A 切到 B，其他都切到 A”这条规则，就是 `9:FF69` 到 `9:FF71` 的两条 `CJNE`/`MOV` 指令。

所有改动过的字节都列在 `firmware/autokvm_patch.txt` 里。完整的分析过程，包括排除了哪些方案以及为什么排除，
都写在 `re/NOTES.zh-CN.md` 里。

### 改用 SPI 编程器手动操作

如果你更想用编程器，而不是通过视频线：先把整颗闪存芯片读出来（比如用 `flashrom` 配合 CH341A），把读出来的文件留作备份，
然后运行 `python patch/mkpatch.py 你的备份.bin patched.bin`，再把 `patched.bin` 写回去。
如果你的固件不是已知的那个版本，`mkpatch.py` 会拒绝运行。这颗闪存芯片的状态寄存器打开了写保护（`0xFC`），
所以你的编程器软件可能需要先解除写保护。补丁只改动代码区；从 `0x0F0000` 开始往后的所有内容，包括你的 HDCP 密钥，
都会和你自己备份里的一模一样。

---

## 许可证

脚本和工具（`tools/`、`patch/`、`re/`）使用 MIT 许可证（MIT license），详见 `LICENSE`。
`firmware/` 里的固件文件包含宏碁和瑞昱的代码，不在这个许可证的范围内。提供这些文件，
只是为了让这台显示器的用户能够检查和修复他们自己的设备。
