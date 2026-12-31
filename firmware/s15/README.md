# Studio S15 · EOS 700D 1.1.5 系统性能与回放

[操作、监测与日志](../../docs/film-s15.md) · [S15 构建包](../../build/700D.115-s15/) · [S14](../s14/README.md) · [本机备份和回退](../../private/README.md)

本版修改运行在佳能 DryOS 上的 Magic Lantern 及 Studio 层。未刷写机身 ROM，未改变相机原厂对焦、测光、曝光、快门、传感器、RAW 记录、供电或存储卡时钟。所有 private 链接仅供本机验证，含私人照片、配置或相机记录。

## 实拍 3088 的故障分析

[原始日志](../../private/backups/before-s15-20261221-031320/ML/FILM/S14.LOG)记录为 Gold 200、E00、进度 100、pv=1。总计 74.491 秒，解码 19.850 秒、调色 25.668 秒、编码 24.876 秒、缓存 0.299 秒、校验 1.908 秒、提交 0.020 秒。等待 0.348 秒可能与其他阶段重合。

从[基础图](../../private/backups/before-s15-20261221-031320/ML/FILM/BACKUP/100CANON/IMG_3088.JPG)重算 3456 行后，S14 与 S15 都输出 9,229,450 字节的[同一张 JPEG](../../private/camera/s14-new/DCIM/100CANON/IMG_3088.JPG)。缩略图、元数据及整文件一致，SHA-256 为 `9bc140ff970d655dc726cc418f04f173368dc49d99e7b64502f1a2481fc548eb`。预览的 559,872 字节图像区与原缓存完全一致。显影成功，故障在后续查看流程。

旧日志没有记录按 PLAY 的失败步骤。显影时只测到 287,384 字节最大连续空间，S14 在切换到原生回放后要一次申请 559,872 字节，可能因碎片或拍摄池不可用失败。另外，旧版只接受指定的三块 YUV 显示页，取得显示后端也只尝试一次。不能据显影阶段的数字断定实机回放失败的唯一原因。

## 查看器

[显示和切换](viewer.inc) · [缓存和解码](play.inc) · [位图转换](palette.c)

- 一帧分成 16 块，每块 27 行、34,992 字节。首选常规内存，次帧分配失败时复用首帧。读入与显示解耦，连续拨轮输入会放弃尚未提交的中间画面。
- 内屏处于原生回放、地址与几何正确才可交换画面。换页或校验变化时不将旧像素写回新页。未知地址、画面变更或没有 YUV 页会启动 BMP 路径，使用现有不透明调色板和量化误差扩散。不会修改硬件调色板。BMP 仅作近似预览。
- [实拍文件测试](../../private/organization/s15-tests/realE.log)使用临时虚拟卡和模拟快门，在没有注入 YUV 页的 700D 上完成 3088，直接按 PLAY 命中缓存。V00、bmp=1，首次打开 327 ms。此数字属于仿真。
- [标准路径](../../private/emulation/s15-view-esc67594/observations.json)使用受保护的测试显示页。准备合成图用时 46–49 ms，第三次模拟缓存缺失后完整解码 1,695 ms。逐像素相同。另一次[碎片与校验故障](../../private/emulation/s15-view-mb7tt3qq/observations.json)限制单次申请不超过 72 KiB，拒绝第二帧，并让第三次校验失败。前后翻片、完整解码、还原原生画面、删除拦截、无页切换、MENU 和 PLAY 均通过。未验证真实机身的屏幕时序。

## 性能与取舍

| 方向 | 实现及边界 |
| --- | --- |
| [唤醒](events.inc) | 以 DryOS 信号量通知快门结束、文件编号、工作队列和回放按键。信号可合并，实际任务保存在队列，属性回调不执行卡操作。保留迟到编号和超时检查。原始分析针对 S13，S14 已移除 film_review。S14 三个任务的名义空闲频率合计 50 次/秒。S15 [仿真](../../private/organization/s15-tests/idleE.log)在 10.84 秒内唤醒 23、6、6 次，合计约 3.23 次/秒。没有测量机身功耗 |
| [画面和资源](graphics/README.md) | 进度、张数、电池、镜头、胶卷等按区域刷新，仍保留异常整屏修复。进度单独更新占屏幕 2.17%–3.28%。显影或查看器开始前回收闲置展架和非当前主题，A/C/E 分别释放 697,315 / 725,914 / 905,553 字节。下次进入展架或切主题时可能有重载等待 |
| [中文和模块](core/README.md) | 缓存字形指针与 4 列缩放掩码，保持描边与裁切。1,260 帧对照一致。64 槽模块采用订阅位图，保留回调顺序、停止条件和卸载回退。固定样本中文绘制指令量下降 43%–79%，模块测试下降 44%–93%。这些是局部基准 |
| [工作区及 I/O](lab.inc) | 最先尝试 256 KiB 常规 JPEG 工作区，解码、缩略图或起始编码无法容纳时可重开 320 KiB 路径。释放图形缓存后按分配情况选择 64、32、16 或 8 KiB 读写块。连续工作只复用非拍摄池的工作区和同配方数据。在任务取消、队列清空和失败时清理。需要切换模式时优先释放拍摄池。为完成文件验证，保留回读、源文件检查和基础图备份 |
| [调色](color/README.md)与 [JPEG](jpeg/README.md) | 优化低光、颗粒计算、Tri-X、ARMv5TE 正向 DCT 和 Huffman 编码。保留 33³ LUT、全部三次随机状态推进、锐化、颗粒和光晕。避免重复贴图、近似颜色或降低 JPEG 质量 |
| [性能监测](monitor.inc) | 只读采样 tskmon，复用原调度计数，不清零任务监视器。显示实测内存、刷新、响应、流 I/O、显影、回放和唤醒。队列及像素数显式传递百分号，避免佳能格式化函数跳过后一个参数 |

对同一张实拍 3088，用 [ARM 对照脚本](../../private/organization/profile_s15.py)运行发布模块。计数覆盖 JPEG、调色、缩略图和预览行，未包含调度、SD 等待、显存提交和整文件回读。

| ARM 指令槽 | [S14](../../private/organization/history/s14/s14-3088-arm.json) | [S15](../../private/organization/history/s15/s15-3088-arm.json) | 减少 |
| --- | ---: | ---: | ---: |
| 读入解码 | 1,734,811,806 | 1,647,641,705 | 5.02% |
| 逐行调色 | 2,505,815,408 | 2,132,228,099 | 14.91% |
| 写出编码 | 2,427,834,668 | 2,071,215,557 | 14.69% |
| 包含其他步骤的总量 | 6,696,273,276 | 5,878,230,632 | 12.22% |

读写时间含文件系统等待，必须用实机 S15.LOG 判断最佳块大小和端到端耗时。未据仿真承诺拨轮 50 ms 目标、拍摄缓冲深度、耗电或每张处理秒数。维持原厂任务优先级，采用主动让出和按需回收，不更改 DryOS 内核调度优先级。

## 交付与复现

`autoexec.bin` 为 585,056 字节，SHA-256 为 `7dd40afb644c0bafc0604f6667ff28f35704cdb978a29e2fbf3a63eb690ba4b9`。将模块页与已修改菜单的重复行从静态镜像改到启动后从模板构造，保留 64 个模块槽位和 50 个已修改项。与 S14 的静态末地址相同。卡上启动文件、符号表、语言包、模块及 JSTREAM.MO 必须配套使用。

- [正式包](../../private/organization/s15-tests/regE.log) · [监测页](../../private/emulation/s15-monitor-62dadhp_/measurements.json) · [Av 与原设置](../../private/organization/s15-tests/avSavedE.log) · [8,608 帧切换](../../private/organization/s15-tests/moveE.log) · [十款配方](../../private/organization/s15-tests/stocksE.log) · [中文与模块](../../private/organization/s15-tests/coreE.log) · [仪表、释放和重启](../../private/organization/s15-tests/surfaceE.log)
- [四张排队、换卷与暂停](../../private/organization/s15-tests/queueE.log) · [三张等待截图](../../private/emulation/s15-queue-17w7lkgv/body-waiting.png) · [四十张小图](../../private/organization/s15-tests/soakD.log) · [低内存重开](../../private/organization/s15-tests/pressureD.log) · [借用 DMA](../../private/organization/s15-tests/dmaD.log)
- [换入失败](../../private/organization/s15-tests/publishD.log)、[已有备份](../../private/organization/s15-tests/existingD.log)、[EXIF 缺失](../../private/organization/s15-tests/exifD.log)、[内存耗尽](../../private/organization/s15-tests/memoryD.log)均未破坏原文件，[瞬时内存不足](../../private/organization/s15-tests/transientD.log)重试成功。标 D 的日志来自最终百分号格式修正前的候选包。D 与 E 的 JSTREAM.MO 完全相同。E 为写卡包。所有模拟快门、内存限制与注入故障仅存在于一次性测试副本。

在 WSL 项目根目录运行，构建会覆盖本地同名输出，测试使用临时虚拟卡。下列命令中 baseline 使用此次留存的基准图，需要换基准时改为新一次自动显影输出路径。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s15
python3 -B tools/arm_test.py --s15
python3 -B emulation/run.py --build s15 --test
python3 -B emulation/s6_av.py --build s15 --saved
python3 -B emulation/film_transition.py --build s15 --av --repeat 2
python3 -B emulation/s15_monitor_test.py
python3 -B emulation/s15_idle.py
python3 -B emulation/s15_surface_test.py --menu
python3 -B firmware/s15/core/verify.py
python3 -B emulation/s15_develop.py
python3 -B emulation/s15_auto.py --side 864 --timeout 150
baseline=private/emulation/s15-auto-d1tnjxyu/DCIM/100CANON/IMG_0001.JPG
python3 -B emulation/s15_queue.py --baseline "$baseline"
python3 -B emulation/s15_queue.py --baseline "$baseline" --borrow-dma
python3 -B emulation/s15_pressure.py --baseline "$baseline"
python3 -B emulation/s15_soak.py
python3 -B emulation/s15_view_test.py
python3 -B emulation/s15_view_test.py --fragmented
for fault in publish existing exif memory transient
do
    python3 -B emulation/s15_auto.py --fault "$fault" --timeout 120 || exit 1
done
python3 -B private/organization/s15_real_diagnose.py --number 3088
python3 -B private/organization/profile_s15.py s14
python3 -B private/organization/profile_s15.py s15
~~~

this software is based in part on the work of the Independent JPEG Group
