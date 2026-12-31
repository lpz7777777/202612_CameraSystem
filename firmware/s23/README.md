# Studio S23 · EOS 700D 1.1.5

[构建脚本](../../tools/build_s23.sh) · [机型集成](700D.115.patch) · [S22 实拍依据](../../private/organization/s22-field/README.md) · [整机仿真](../../emulation/README.md)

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

[展架打包工具](pack_shelf.py) 读取已验证的 S4 调色板图，按 45 个独立块无损压缩。WSL 采用 liblz4 1.9.4。构建检查各块压缩结果及回读，机身按 [清单](src/menu/roll_hash.h) 校验并解压到复用的单块工作区。S23 的 shelf.dat 需要与本版启动文件配套。

## 从现场问题到实现

S22 的实拍日志出现 241,540 字节的最大连续块快照，旧版曜黑光圈整块 241,508 字节，另需保留 2,048 字节余量。整幅展架则需 451,136 字节。旧版在显影前回收图片，每次菜单会话只尝试加载一次。Q 改变了偏好，但缺图时仍然显示列表。[旧版仿真复现](../../private/organization/s23-tests/art-s22-repro.log)

- [三套仪表](src/display/themes.inc)不再随每张显影回收，曜黑光圈按边框和表数据分配。读完并通过整包校验后再发布指针。
- [展架缓存](src/menu/reclaim.inc)顺序预取，优先保留可见块。内存紧张时可借用非取景状态下画布尾部，不覆盖仪表像素。切回取景前归还。工作区一次解码一块，失败保留列表和有限重试。键盘和菜单绘制不在持锁期间读图。
- [任务文件](src/storage/README.md)区分进阶 JPEG、CR2 主预览和最终只读复核。队列及模块表移出紧张的小内存区，复核复用现有 DMA 工作区。监视与显影线程分开，调试页从[六次内存记录](src/lab/recent.inc)读取，不扫 DCIM。
- [显影记录](src/runtime/job_monitor.inc)和[日志解析](../../tools/s23_log.py)配套。`ticket` 为记录版本，`job` 和 `recipe` 在文本日志中用十六进制。结合同一启动的路径、序号、`resume`、`outcome` 与 `raw` 核对。诊断记录只包含统计，不嵌入图像。

## 重建与复测

在本机 WSL 工程根目录，使用本地 Ubuntu 交叉编译工具链、胶卷打包依赖和已备份的 700D 资源。`build.sh` 写入本版本地发布目录，不写相机卡。两次隔离构建对照 [82 项发布清单](release.sha256)。脚本会拒绝清单外的文件。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s23
bash firmware/s23/verify.sh
bash firmware/s23/verify.sh --camera
~~~

默认验证清单、45 块展架、任务、内存、参数回报、故障恢复及 ARM 像素。`--camera` 增加虚拟机测试，需要私有 ROM 和本地原片，按顺序耗时较长。实拍通知、内存上限、停机和错误通过临时测试构建注入。重启及原生回放使用发布程序。需要区分实际执行的用例和可选复测集合，请查看[本次记录](../../private/organization/s23-tests/README.md)。虚拟卡结果不能代表实机吞吐、镜头行为或供电。

[相机操作](../../docs/studio-s23.md) · [显影记录翻译](job-labels.txt) · [仿真工具](../../emulation/README.md) · [下一阶段](../../docs/studio-next.md)
