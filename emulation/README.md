# EOS 700D 仿真 · Studio S39

[启动仪表](Start-700D.cmd) · [打开胶片](Start-Film.cmd) · [自动测试](Test-700D.cmd) · [S39 整机回归](../firmware/s39/tests/suite.py) · [构建与依赖](../docs/BUILD.md)

三个 Windows 入口均指向 S39，使用 Ubuntu 默认用户。首次运行需要自行准备对应工作区、机身 ROM 和串行闪存。硬件试验耗时与实际 DMA 行为只能通过实机核验。旧版本入口保留在 [versions](versions/)。

### 历史验证

S31 的 13 项整机仿真全部通过，包括[常规 8 项](../private/organization/s31-tests/suite/1d9b45ec81b7/summary.json)和[另行运行的 5 项照片场景](../private/organization/s31-tests/suite/1d9b45ec81b7/photo-cases.json)。测试涵盖 S30.2 升级、Test+ 跨重启授权与撤销、离屏界面、更新回退以及显影中断。常规 `Test-700D.cmd` 检查仪表与菜单，完整专项测试另见[复测步骤](../firmware/s31/tests/README.md)。[实机联调与试拍](../docs/studio-s31.md)

S30.2 已通过整机仿真。可查看[三次开机](../private/organization/s30b-tests/boot/)、[离屏画面](../private/organization/s30b-tests/transport/)和[更新流程](../private/organization/s30b-tests/ptp/)的专项测试。[联机操作与重启后复核](../docs/studio-s30.md) · [S30.1 仿真和暂存记录](../private/organization/s30a-tests/README.md)

[S30.2 实机联调](../private/organization/s30b-tests/README.md)另取得 5 帧 720 × 480 的离屏画面，验证了导航和菜单选择移动。[仪表](../private/organization/s30b-tests/live/01-dash-202410-035604.png)和[胶卷展架](../private/organization/s30b-tests/live/03-right-202411-107045.png)由真实 700D 绘制。接线时 `screen=0`、`locked=95`，机身液晶显示与原生 PLAY 响应未确认。该轮实拍 3199 由佳能 EDSDK 触发。

[S29.2 机身开关与虚拟传输](../firmware/link/ptp/) · [验证记录](../private/organization/link-tests/README.md) · [S29.2 截图](../private/emulation/runs/s29b/)

[S29.1 采集仿真](s29a_probe.py) · [回放与重启](../firmware/s29a/pause/README.md) · [发布验证](../private/organization/s29a-tests/README.md) · [按版本保存的输出](../private/emulation/runs/README.md)

[S29 记录模块仿真](s29_probe.py) · [七项机身测试](../private/organization/s29-tests/README.md) · [纯佳能与 S28 对照](../research/s29/native/README.md)。S29 沿用 S28 拍摄及显影，基础界面可运行 `python3 -B emulation/run.py --build s29 --test`。

| 想看什么 | 打开 |
| --- | --- |
| S28 显影顺序与分块设置 | [实机验收](../docs/studio-s28.md) · [复测命令](../firmware/s28/README.md) |
| S22 运行时与参数确认 | [实机验收](../docs/studio-s22.md) · [复测命令](../firmware/s22/README.md) |
| S21 显影恢复与 CR2 主预览 | [开关和恢复](../docs/film-s21.md) · [仿真复测](../firmware/s21/README.md) |
| S19 按需取景 | [机身操作](../docs/film-s19.md) · [仿真测试](../firmware/s19/README.md) |
| S18 原生回放 | [操作与限制](../docs/film-s18.md) · [原生读卡与显影测试](../firmware/s18/README.md) |
| S17 主图回放 | [全屏与 1:1 操作](../docs/film-s17.md) · [图像质量与按键验证](../firmware/s17/README.md) |
| S16 取景与机内相册 | [相册按键](../docs/film-s16.md) · [复测与实拍样本使用范围](../firmware/s16/README.md) |
| S15a 回放闪退修复 | [回放与故障复测](../firmware/s15a/README.md) |
| S15 显影回放与底层优化 | [操作](../docs/film-s15.md) · [整机与压力测试](../firmware/s15/README.md) |
| S14 快速查看器 | [操作](../docs/film-s14.md) · [显影与翻片测试](../firmware/s14/README.md) |
| S13 显影故障定位 | [错误码](../docs/film-s13.md) · [内存压力与新拍文件保护](../firmware/s13/README.md) |
| S12 连拍排队 | [进度恢复与文件保护](../firmware/s12/README.md) · [按键与成片查看器](../docs/film-s12.md) |
| S11 机内显影 | [新拍成片与故障测试](../firmware/s11/README.md) · [机身操作](../docs/film-s11.md) |
| S10 六格和四向快捷选择 | [三主题互动预览](../previews/s10/index.html) · [固件验证](../firmware/s10/README.md) |
| S9 叶片逐档检查与快捷菜单 | [S9 实际渲染图](../previews/s9/index.html) · [弹窗设计稿](../design/popup-concepts/index.html) |
| S8 三款仪表、光圈变化和十种卷身 | [S8 互动机背](../previews/s8/index.html)，浏览器直接打开 |
| 佳能系统和魔灯的完整菜单流程 | [Start-700D.cmd](Start-700D.cmd) |
| 跳到胶片展架 | [Start-Film.cmd](Start-Film.cmd) |
| 自动重放操作，保存检查截图 | [Test-700D.cmd](Test-700D.cmd) |
| S9 至 ZH1 的旧界面 | [历史版本入口](versions/README.md) |

**只想比较外观时，先打开互动机背。** 按 `A`、`C`、`E` 或数字 1–3 切换主题，上下键轮换四组模拟曝光，方括号切换 C 的卷身。另有[五款概念图](../design/dashboard-concepts/index.html)和带试色示意的 [S6 预览](../previews/s6/index.html)。

## 操作虚拟相机

启动后按垃圾桶打开快捷，进入胶片栏目用 Q 切换列表与立体展架，转主拨轮选卷。菜单里「调试 → 显影记录」显示当前任务及最近六次处理。普通启动的临时卡没有个人照片，也不模拟传感器取景。要检查原生回放和实时预览，请使用 [S28 专项测试](../firmware/s28/README.md)。

双击 [Start-700D.cmd](Start-700D.cmd)，等装镜头提示或灰色网格消失，画面进入拍照 **M** 档后单击窗口。按 **Delete** 打开魔灯。若出现开发版提示，阅读后按一次 **→** 继续。

### 快调面板

拍照待机按 Q，方向键选格，方括号预选，空格确认，M 返回，Q 退出。待机上、左、下、右分别是白平衡、驱动、照片风格、自动对焦。虚拟机没有镜头。胶片页按 I 选择用户照片风格绑定。

### 换仪表

1. 在「快捷」页第一项按一次 **↑**，选中末项「偏好设置」。按空格进入，第一行可切换语言。
2. 按五次 **↓** 到「仪表主题」。上一行「拍摄仪表」应为「现代」。
3. 按空格，再按 `[` 或 `]` 选择「A 曜黑光圈」「C 柯达暗房」「E 冰蓝航迹」或「经典」。按空格确认，按 **Delete** 返回。新配置默认使用 A。虚拟机未接镜头，光圈和焦距可能留空。

### 换胶片

- 在「快捷」页按 **→**，或选「胶片模拟」按空格。**← → 切换栏目，方括号模拟主拨轮换卷**。按 **Q** 在展架与列表间切换。上下键在展架里换分类，在列表里换行。按空格应用，按 **M** 从展架返回快捷页。
- 在拍照待机时按 **L** 开启实时取景。长按空格约半秒，见到选片条后松开。按 `[`、`]` 或上下键选择，空格保留，**M** 取消。也可以在取景中进入胶片页，按 **P** 预览选中的配方。
- 取景背景为灰色。仿真可检查[配方应用和恢复](700D-wb-shift.md)，实际色彩、镜头与传感器响应、触控、写卡速度及稳定性需在机身上确认。

| 键盘 | 机身按键 |
| --- | --- |
| Delete | 垃圾桶，打开或关闭魔灯 |
| ← → / ↑ ↓ | 方向键 |
| 空格 / Q | SET / 快速控制 |
| L / P | 实时取景 / 回放 |
| M / I | MENU / INFO |
| `[` / `]` | 快门旁的主拨轮 |
| F10 | 正常关机 |

每次启动都会新建临时虚拟卡，退出后丢弃这轮设置。启动器不读写实体 SD 卡，不安装固件，也不联网。仿真中的时间、计数和剩余空间与实体相机无关。

## 开发和验证

在项目根目录的 WSL 终端中运行。三条命令分别对应待机、直达胶片和无窗口测试。**命令行请明确写 `--build s35`**，省略时为兼容旧脚本会启动 ZH1。

```sh
python3 -B emulation/run.py --build s35
python3 -B emulation/run.py --build s35 --gallery
python3 -B emulation/run.py --build s35 --test
```

自动测试会检查仪表、十款配方的展架与列表、取景选片、保留、取消、恢复、间隔拍摄、计算联动、语言切换和模块页。检查截图写入 `private/emulation/` 下各自的独立目录。文字、颜色和排版仍需查看截图。

| 专项测试 | WSL 命令 |
| --- | --- |
| S35 缓存计数和虚拟机快照 | `python3 -B research/s35/cache/check.py --linked --virtual` |
| S34 已构建固件的原生小堆分类与虚拟机快照 | `python3 -B firmware/s34/heap/test_arm.py --virtual` |
| S10 面板、读回、绑定、过渡和虚拟镜头 | [逐项命令](../firmware/s10/README.md) |
| S9 切换主题、重启保存和资源损坏回退 | `python3 -B emulation/s9_menu_test.py` |
| 用临时测试构建模拟光圈与曝光，比较局部和完整重绘 | `python3 -B emulation/s9_dashboard_test.py` |
| 模拟叶片局部刷新到一半时翻页 | `python3 -B emulation/s9_dashboard_test.py --flip` |
| C 切换曜黑光圈并连续选卷，限制连续内存 | `python3 -B emulation/s23_art.py --build s28 --theme C --spin` |
| 从列表起步，E 切换曜黑光圈 | `python3 -B emulation/s23_art.py --build s28 --theme E --list-first --spin` |
| CR2 对齐读取、切换和重启 | `python3 -B emulation/s28_preferences.py` |
| 场景、收藏、布局与重启 | `python3 -B emulation/s28_personal.py` |
| 显影中心 | `python3 -B emulation/s28_center.py` |
| 三套仪表与原生入口 | `python3 -B emulation/s28_dash.py` |
| 取景增强、对比、构图标记 | `python3 -B emulation/s28_live.py --case finder compact guides compare` |
| 显影记录面板、进度和完成后的行内容 | `python3 -B emulation/s28_art_jobs.py` |
| 逐帧检查快捷页与胶片页之间的切换 | `python3 -B emulation/film_transition.py --build s28 --av --repeat 2` |
| Av 档待机与取景按键 | `python3 -B emulation/s6_av.py --build s28 --saved` |
| 重启及胶卷图片缺失时的回退 | `python3 -B emulation/s5_reboot.py --build s28 --missing-art` |

`--saved` 从 `private/settings/s28/` 复制留存配置到临时构建。若没有对应版本的快照，可去掉这个参数使用构建内的配置。脚本文件名中的 S5、S6 表示最初编写它们的版本，实际测试版本以命令参数为准。

## S34

复测 S34 时在 WSL 工程根目录执行 `python3 -B emulation/run.py --build s34`。加 `--gallery` 直达胶卷页，加 `--test` 运行无窗口测试。

[S34 整机回归](../firmware/s34/tests/suite.py) · [小堆测试](../firmware/s34/heap/test_arm.py) · [硬件研究](../research/s34/README.md) · [验证步骤](../docs/studio-s34.md) · [S34 记录](../private/organization/s34-tests/README.md)

## S33

复测 S33 时在 WSL 工程根目录执行 `python3 -B emulation/run.py --build s33`。加 `--gallery` 直达胶卷页，加 `--test` 运行无窗口测试。更早的 S32 使用 `--build s32`。

[S33 整机回归](../firmware/s33/tests/suite.py) · [内存回调测试](../firmware/s33/heap/README.md) · [硬件研究](../research/s33/README.md) · [验证步骤](../docs/studio-s33.md) · [S33 记录](../private/organization/s33-tests/README.md) · [S32 记录](../private/organization/s32-tests/README.md)

## 文件与本机依赖

- `emulation/` 根目录放三个当前入口、[run.py](run.py) 和互相导入的 Python 测试。`versions/` 存放旧版入口，`cache/` 仅存本地缓存。启动脚本使用 `python3 -B`，不会再生成 Python 字节码缓存。
- `build/700D.115-s35/` 提供本轮开发固件。`private/rom/` 内的 `ROM0.BIN`、`ROM1.BIN` 各 16 MiB，`SFDATA.BIN` 为 8 MiB，均来自本机 700D。QEMU 使用 ROM1 和串行闪存启动，临时卡还会带上两份 ROM 备份，避免魔灯首次启动时访问未模拟的硬件。
- `optional/sf_dump.mo` 仅供首次备份串行闪存时使用。上游 [sf_dump 说明](https://github.com/reticulatedpines/magiclantern_simplified/tree/ed3e7c0dfacfdeaf3349dee73edf9e3621217462/modules/dev_tools/sf_dump)记录了备份位置 `ML/LOGS/SFDATA.BIN`。已完成导出，不需要再次启用该模块。请勿上传 `private/` 或虚拟卡镜像。
- 本机启动脚本使用 WSL 的 `Ubuntu`、默认用户、WSLg 和 Python 3。`~/ml700d-qemu/` 包含 `qemu/` 源码、`build/` 原版、`build-studio/` 白平衡补丁版、`local/` 下的 mtools、SDL2、libfdt、libcapstone 等依赖和 `env.sh`。项目内部按相对路径定位。
- `s9_dashboard_test.py` 还需 `~/ml700d-work/s9.path` 指向的 S9 源码和 `~/ml700d-work/env.sh` 中配置的交叉编译工具。测试在临时副本中注入模拟参数，不修改发布构建。

采用 [QEMU-EOS 的 4b667a1 版本](https://github.com/reticulatedpines/qemu-eos/tree/4b667a1d3c08ab7a55835d15ddbd884fa754946d/magiclantern)，使用其 [700D 机型参数](https://github.com/reticulatedpines/qemu-eos/blob/4b667a1d3c08ab7a55835d15ddbd884fa754946d/hw/eos/model_list.c#L374-L383)、[串行闪存](https://github.com/reticulatedpines/qemu-eos/blob/4b667a1d3c08ab7a55835d15ddbd884fa754946d/hw/eos/eos.c#L2047-L2052) 和[键盘映射](https://github.com/reticulatedpines/qemu-eos/blob/4b667a1d3c08ab7a55835d15ddbd884fa754946d/hw/eos/mpu.c#L685-L766)。本机构建使用 SDL 窗口，自动截图使用无窗口模式。
