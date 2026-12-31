# Studio S20 · EOS 700D 1.1.5 配对 CR2 胶片预览

> **S20 旧版使用提醒**　把主预览追加在 CR2 文件尾可能引起佳能目录任务内存不足。请使用 [S21 兼容布局与恢复说明](../../docs/film-s21.md)，保留下文供历史复测。

[操作与恢复](../../docs/film-s20.md) · [原理研究](../../docs/research-cr2-s19.md) · [本机测试记录](../../private/organization/s20-tests/) · [S19 取景](../s19/README.md)

## 修改范围

在 S19 基础上由 [s20_raw.py](../../tools/s20_raw.py) 接入后台显影、仪表及偏好项。沿用 S18 的 JSTREAM、全部十卷 LUT、原生 PLAY 和 S19 取景策略。默认启用 `studio.lab.raw`。仅 700D 原厂 1.1.5 的特定 RAW + L Fine 文件格式获准更新。没有 ROM 写入，也没有扫描并改装历史照片的工具。

- 监看任务在曝光前分别记录未来 JPG、CR2 两个名称是否空闲，沿用 32 个槽的窗口与编号代次。属性回调记录拍摄时的选项和画质，不在回调中做文件 I/O。自动任务必须先成功发布同名进阶 JPG。手动副本、未通过预检、未配对、关闭开关、宽高或画质不符直接跳过。
- [布局与配对](cr2_layout.h) 限定目录条目、固件版本、机型、尺寸、区间、对齐、文件结尾和帧头。用原始拍摄日期、亚秒和完整的 1,536 字节佳能 CameraInfo 交叉核对 JPEG 与 RAW。拒绝未知布局和已追加文件。换机型、改变设置或佳能改动元数据布局可能触发保守跳过。
- [读写与校验](cr2_preview.inc) 在 `ML/FILM/OUT/<目录>/<编号>.TMP` 创建全新候选。原 CR2 始终只读。仅在候选中改写 IFD0 的 StripOffsets 和 StripByteCounts（本机文件内值字段分别位于字节偏移 98 和 122）。原长度向上对齐到 4 字节，填 0 到 3 个零，再追加 SOI 和去除前导 APP 段的 JPEG 压缩流。未重新有损编码。IFD1 缩略图、IFD2 RGB 图、IFD3 无损 RAW 数据以及旧 IFD0 图像均保留。
- 使用两页 8 到 64 KiB 的固定 DMA 缓冲，分块让出拍摄资源。关闭候选并重开，对照两个源逐字节比对整份输出，复验进阶 JPEG 的编码流校验值。校验时从两份源重新生成应有的文件内容。发布前再次检查文件尺寸、源前 4 KiB 校验值、备份空闲、相机状态和取消标记。可用空间门槛为原始 CR2 加完整进阶 JPG 加 16 MiB。
- 只在允许提交的待机状态，把原 CR2 改名到 `ML/FILM/BACKUP/<目录>/` 后，再把候选移到 DCIM 原名。第二步失败时在安全条件下尝试将原件移回。若无从确认原件已归位，保存临时文件和原件，锁存 `RAW !`，本次开机停止继续改 CR2。JPEG 已先独立完成。FAT 的两次改名存在断电窗口，校验不能消除断电和存储介质故障风险。
- [词条](raw-labels.txt) 和 [卡内说明](READ.ME) 随包发布。诊断为 `ML/FILM/S20.LOG`，`raw` 和 `rawms` 独立记录 CR2 结果与耗时，见[状态表](../../docs/film-s20.md#日志)。日志是尽力记录，关机或其他任务占用时可能缺行。

## 复测结果与范围

| 测试 | 结果 |
| --- | --- |
| [结构与配对](../../private/organization/s20-tests/check-layout.log) | 主机检查离线 118 张原件，28 组 1.1.5 配对通过，90 组较早版本排除，13,806 次错配全被拒绝。重复追加、长度、标签和帧头破坏被拒绝。 |
| [内存文件故障注入](../../private/organization/s20-tests/check-faults.log) | 正式读写逻辑直接包含到主机测试，4 档缓冲和 18 项故障路径通过，含短读写、空间不足、取消、临时文件损坏、改名失败和两次改名间停机。无法模拟实际存储卡在断电时的物理损坏。 |
| [自动显影与原生读取](../../private/organization/s20-tests/real-normal.log) | 3089 的私有副本在一次性虚拟卡触发快门事件，机内 ARM 代码输出进阶 JPG 和新 CR2，两个原件逐字节备份。正式包重启后原生 PLAY 覆盖新预览全部 9,162,332 字节，旧预览仅重叠 384 字节。 |
| [预建索引的同次开机 PLAY](../../private/organization/s20-tests/real-indexed.log) | 仿真缺少真实快门的佳能索引通知，先建同名 DCF 索引，再模拟生成该照片。同次开机按 PLAY 读取完整追加图。仿真只验证读卡范围，不能确认实机快门索引、缓存失效、缩略图、LCD 显示和放大解码。 |
| [独立解码](../../private/organization/s20-tests/real-codec.log) | 仿真 CR2 与主机独立生成的候选逐字节相同，SHA-256 均为 `302ad07b9835fd0978fc9e62f62facb01e4dd680da8a04cb3a8a5012477f6f9c`。LibRaw 0.22.0 比较完整传感器数组和主预览解码结果。尚未在 Canon DPP 等软件确认。 |
| 异常流程 | [已有同名 RAW](../../private/organization/s20-tests/real-historic.log)、[错配](../../private/organization/s20-tests/real-mismatch.log)、[截断](../../private/organization/s20-tests/real-malformed.log)、[已有备份](../../private/organization/s20-tests/real-existing.log)、[候选损坏](../../private/organization/s20-tests/real-verify.log)、[关闭选项](../../private/organization/s20-tests/real-disabled.log)、[无 RAW](../../private/organization/s20-tests/real-missing.log) 均未改写原 RAW。模拟[换入失败](../../private/organization/s20-tests/real-rename.log)恢复原件，[双重改名失败](../../private/organization/s20-tests/real-recovery.log)保留备份和候选，锁存恢复警告。 |
| [菜单开关](../../private/organization/s20-tests/raw-menu.log) | 正式包默认开，SET 关闭、关机重启、再开启，检查保存值及 JPEG 自动设置相互独立。 |
| 回归 | [Av 拨轮](../../private/organization/s20-tests/av.log)、[实时取景](../../private/organization/s20-tests/live.log)、[运行监测及快调](../../private/organization/s20-tests/runtime.log)、[队列](../../private/organization/s20-tests/queue.log)、[借用 DMA](../../private/organization/s20-tests/borrow.log)和 [JPEG 发布失败](../../private/organization/s20-tests/faultpublish.log)通过。队列用四张 JPEG 和受保护的占位 RAW，不代表四张完整 CR2 的实机速度。第一次并行测试未捕捉到取景组合键反馈，未改程序和断言的[完整重跑](../../private/organization/s20-tests/reg-retest.log)通过。 |

## WSL 复测

从项目根目录运行。整机仿真依赖本地转储和模拟环境。真实样片测试读取私有离线备份，输出仅存一次性虚拟卡。注入测试版本不能放到机身使用。

```bash
source ~/ml700d-work/env.sh
bash tools/build.sh s20
export STUDIO_S15_RELEASE=s20
python3 -B firmware/s20/test_layout.py
python3 -B firmware/s20/test_preview_faults.py
python3 -B emulation/run.py --build s20 --test
python3 -B emulation/s20_preferences.py
python3 -B emulation/s6_av.py --build s20 --saved
python3 -B emulation/s16_runtime_monitor.py
python3 -B emulation/s16_live_test.py --tree s20 --mode regular
python3 -B emulation/s18_queue.py
python3 -B emulation/s18_queue.py --borrow-dma
python3 -B emulation/s15_auto.py --fault publish
python3 -Bu private/organization/s20_real.py --reboot
python3 -Bu private/organization/s20_real.py --case indexed --reboot
python3 -Bu private/organization/s20_real.py --case existing historic malformed mismatch
python3 -Bu private/organization/s20_real.py --case verify change first rename recovery
python3 -Bu private/organization/s20_real.py --case temp disabled missing
```

主机另可在安装 numpy、rawpy、simplejpeg 后执行 `python -B private/organization/s20_real.py --codec`。对新拍文件使用[只读核对工具](../../tools/check_s20_preview.py)。

[构建记录](../../private/organization/s20-tests/build.log) · [自动显影验证脚本](../../private/organization/s20_real.py) · [菜单验证脚本](../../emulation/s20_preferences.py)

发布版 autoexec.bin SHA-256 为 `3e7b6876937b433cea622c1682b2d4c6819ee2c6660410376fa39ca6e9d59712`。

this software is based in part on the work of the Independent JPEG Group
