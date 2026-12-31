# Studio S18 · EOS 700D 1.1.5

[操作及文件位置](../../docs/film-s18.md) · [本次测试日志](../../private/organization/s18-tests/) · [上一版](../s17/README.md)

## 变更范围

[构建脚本](../../tools/build.sh) 在 S16 调度和取景层之后运行 [s18_native.py](../../tools/s18_native.py)，跳过 S16、S17 的相册层。生成代码中的 PLAY 拦截、查看器任务、专用信号、预加载内存分支和 PV 生成都已移除。原版魔灯模块仍配套保留，包括文件管理器使用的模块。取景选卷时的 PLAY 快捷键不变。

[编解码构建](accel/build.sh) 保留显影用的优化和 EXIF 缩略图处理，去除查看器的导出和调色板。与 S17 相比，主程序 ELF 的 text、data、bss 合计从 682210 降至 657313 字节，JSTREAM 链接对象的代码从 91774 降至 87902 字节。另有旧缓存保留在存储卡上，不再读写。

- 显影允许在原生回放时继续计算。最终替换前若正在回放、快评或开启菜单，等待回到拍摄待机。若最后检查原图时发生状态切换，等待后重新检查备份、长度和来源。两次改名之间仍有断电风险。
- 不写 CR2，不改图像画质、DCF 目录、文件编号，也不新建独立回放副本。自动写回成功后仅查询同名 CR2 是否存在，记录到 S18.LOG 的 paired。日志为尽力写入，不含照片内容。
- 原回放相关监测行改为读写 KiB、写回阶段耗时、两路唤醒计数和等待队列长度。写回阶段可含等待，不能把它和 wait 简单相加。

## 仿真结果

| 实验 | 核对结果 |
| --- | --- |
| [原生回放对照](../../private/organization/s18_probe_native.py) | 空卡、已有单 JPEG、已有配对、建索引后替换单 JPEG 和替换配对都按一次 PLAY 进入佳能。建索引后同名替换用一次性测试固件模拟，其他三组使用发布固件 |
| [单 JPEG](../../private/organization/s18-tests/native-s18-swap.log) / [RAW+JPEG](../../private/organization/s18-tests/native-s18-swap-pair.log) | 读卡记录分别覆盖 7802345 字节的进阶 JPEG，以及 CR2 内嵌的 2337019 字节预览。配对回放没有读取同名 JPG |
| [实拍 3089 副本](../../private/organization/s18-tests/realA.log) | 用基础 JPEG 自动显影，9184672 字节成片与机身参考逐字节一致，CR2 和基础备份保持原样，未写 PV 和 VIEW.LOG |
| [写回时按 PLAY](../../private/organization/s18-tests/guardB.log) | 在临时构建中延长检查窗口，实发仿真按键。等待退出后再次检查并写回，主图、缩略图和原图备份均通过 |
| [常规队列](../../private/emulation/s18-queue-7p9wc24n/) / [借用 DMA](../../private/emulation/s18-queue-gno_46jr/) | 两轮各四张，进度暂停后恢复，保护已有图和 CR2 测试文件。各轮同号结果一致 |
| [备份冲突](../../private/organization/s18-tests/existingB.log) / [强制改名失败](../../private/organization/s18-tests/fault-publish.log) | 分别拒绝覆盖已有备份、恢复原 JPEG，无残留输出。首次冲突用例在拍摄仪表恢复前取样，复跑通过 |
| 菜单、Av、Q、四向、取景 | regA、av、runtime、live 均通过。取景使用注入的测试帧，未测实机速度 |

仿真器能跟踪读卡，并不能完整还原佳能 JPEG 硬件。无索引照片时可进出回放。有历史实图时，纯佳能对照与 S18 都在第二次按 PLAY 后留在原生模式。无法据此判断实机翻片、缩放、触控、退出或缓存刷新。S18 的实机操作仍待确认。

## 复测

在项目根目录的 WSL 环境执行。临时测试固件只用于虚拟卡。最后两条依赖本地照片和机身资料。

```bash
source ~/ml700d-work/env.sh
bash tools/build.sh s18
export STUDIO_S15_RELEASE=s18
python3 -B emulation/run.py --build s18 --test
python3 -B emulation/s6_av.py --build s18 --saved
python3 -B emulation/s16_runtime_monitor.py
python3 -B emulation/s16_live_test.py --tree s18
python3 -B emulation/s18_queue.py
python3 -B emulation/s18_queue.py --borrow-dma
python3 -B emulation/s18_play_guard.py
python3 -B emulation/s15_auto.py --fault existing
python3 -B emulation/s15_auto.py --fault publish
python3 -B private/organization/s15_real_diagnose.py --number 3089 --timeout 460
python3 -B private/organization/s18_probe_native.py --build s18 --case empty jpeg pair swap swap-pair
```

发布版 SHA-256

- autoexec.bin　`8cfcb9723e3d48c4e86ec0eddb9cec520353b952423599c2c13f3ef4c811f9a9`
- ML/FILM/JSTREAM.MO　`5bec13b351fa208ca8f5f760b7086365cb63a1ad72abc0b497f5e8ccf6d5cd7a`

this software is based in part on the work of the Independent JPEG Group
