# Studio S24 · EOS 700D 1.1.5

[构建脚本](../../tools/build_s24.sh) · [机型集成](700D.115.patch) · [S23 最近实拍](../../private/organization/s23-field/README.md) · [整机仿真](../../emulation/README.md)

## 本轮变动

- [仪表与弹窗](display/README.md)提供三套主题的常规、极简显示，显示状态与六格使用同一份布局。PLAY 和 LV 在弹窗退出、相机回到可接手状态后仅转交一次。方向键松开与半按分别处理。
- [场景和布局](src/menu/personal.inc)在确认应用配方之后再恢复偏好。槽位使用 [3 位编号](src/menu/layout.h)，重复或越界时回到默认排列。快捷重排只改原八项的链表关系，发现第三方菜单结构时跳过。最近列表只记录经机身确认的装卷。
- [取景](LIVE.md)有对比、隐藏、四档长按设置和四个原生裁切标记。[显影中心](src/lab/README.md)通过工作任务提交暂停、取消和重试命令。只有在中心处于前台且其他安全条件仍成立时，菜单内才允许完成显影。
- [计时](src/runtime/latency.inc)每通道使用 32 字节直方图，单次开机最多 65,535 个有效样本。分档保守取上界，不在中断屏蔽时排序、计时或读写卡。记录从未被替代的预选帧和半按分派。字段定义见[实机操作](../../docs/studio-s24.md#日志与性能)。
- [加速试验](experiment/README.md)保留为本地对照，正式版沿用 S23 成像通路。S23 实拍四张的重放结果已分别与原输出核对。

## 内存与 ARM 互操作

[构建期整合](integrate.py)在临时源码树对菜单、资源、面板及部分显影管理函数使用 Thumb-1。引导、IRQ 临界区、成像热循环和原有模块入口保持 ARM。最终 ELF 静态合计 680,667 字节。与 S23 的 680,497 字节相近，这个数值不能代表运行中的最大连续内存。

初版仿真停在佳能仪表。旧 strlen、strcpy 汇编与绝对地址的 DryOS 锁入口不能直接用 Thumb 短跳调用。主程序改用带正确指令集标记的 ARM 字符串实现，锁通过显式长调用转交。启动加载器不替换。每次构建后用 [test_interwork.py](test_interwork.py) 审核直接调用、跳板、目标地址和返回方式。动态回调另在仿真里覆盖，静态测试不能证明所有运行分支均被执行。

## 找代码

| 位置 | 职责 |
| --- | --- |
| [runtime](src/runtime/) | 任务唤醒、内存、按键路由、供电与诊断 |
| [display](src/display/) | A、C、E、光圈叶片、局部刷新、取景共享画布 |
| [menu](src/menu/) | 胶卷展架、列表、拨轮与 Q、菜单提交和图形缓存 |
| [controls](src/controls/) | 配方、照片风格、快调参数、取景滤镜 |
| [storage](src/storage/) | 续作记录、CR2 布局、流式生成及复核 |
| [lab](src/lab/) | 拍摄监听、显影、JPEG 编解码接口与错误状态 |
| [language](src/language/) | 字形、词条、语言包读取和绘制 |
| [display 测试](display/) · [参数测试](params/) | 主机、ARM 和整机测试，无需写入实体卡 |

开发时按职责在上述目录编辑。构建只向临时上游工作树复制 .inc 和 .h，重复文件名会中止构建。旧版源码和发布包保留各自的目录结构。

## 资源

[展架打包工具](pack_shelf.py) 读取已验证的 S4 调色板图，按 45 个独立块无损压缩。WSL 采用 liblz4 1.9.4。构建检查各块压缩结果及回读，机身按 [清单](src/menu/roll_hash.h) 校验并解压到复用的单块工作区。S24 的 shelf.dat 需要与本版启动文件配套。

## 从现场问题到实现

S22 的实拍日志出现 241,540 字节的最大连续块快照，旧版曜黑光圈整块 241,508 字节，另需保留 2,048 字节余量。整幅展架则需 451,136 字节。旧版在显影前回收图片，每次菜单会话只尝试加载一次。Q 改变了偏好，但缺图时仍然显示列表。[旧版仿真复现](../../private/organization/s23-tests/art-s22-repro.log)

- [三套仪表](src/display/themes.inc)不再随每张显影回收，曜黑光圈按边框和表数据分配。读完并通过整包校验后再发布指针。
- [展架缓存](src/menu/reclaim.inc)顺序预取，优先保留可见块。内存紧张时可借用非取景状态下画布尾部，不覆盖仪表像素。切回取景前归还。工作区一次解码一块，失败保留列表和有限重试。键盘和菜单绘制不在持锁期间读图。
- [任务文件](src/storage/README.md)区分进阶 JPEG、CR2 主预览和最终只读复核。队列及模块表移出紧张的小内存区，复核复用现有 DMA 工作区。监视与显影线程分开，调试页从[六次内存记录](src/lab/recent.inc)读取，不扫 DCIM。
- [显影记录](src/runtime/job_monitor.inc)和[日志解析](../../tools/s24_log.py)配套。`ticket` 为记录版本，`job` 和 `recipe` 在文本日志中用十六进制。结合同一启动的路径、序号、`resume`、`outcome` 与 `raw` 核对。诊断记录只包含统计，不嵌入图像。

## 重建与复测

在本机 WSL 工程根目录，使用本地 Ubuntu 交叉编译工具链、胶卷打包依赖和已备份的 700D 资源。`build.sh` 写入本版本地发布目录，不写相机卡。两次隔离构建对照 [86 项发布清单](release.sha256)。脚本会拒绝清单外的文件。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s24
bash firmware/s24/verify.sh
bash firmware/s24/verify.sh --camera
~~~

默认验证清单、45 块展架、任务、内存、参数回报、故障恢复及 ARM 像素。`--camera` 增加虚拟机测试，需要私有 ROM 和本地原片，按顺序耗时较长。实拍通知、内存上限、停机和错误通过临时测试构建注入。重启及原生回放使用发布程序。需要区分实际执行的用例和可选复测集合，请查看[本次记录](../../private/organization/s24-tests/README.md)。虚拟卡结果不能代表实机吞吐、镜头行为或供电。

[相机操作](../../docs/studio-s24.md) · [显影记录翻译](job-labels.txt) · [仿真工具](../../emulation/README.md) · [下一阶段](../../docs/studio-next.md)
