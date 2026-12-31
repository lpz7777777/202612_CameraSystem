# EOS 700D 1.1.5 固件开发目录

[S39 内核和实机图带](s39/README.md) · [实测报告](../docs/studio-s39.md)

[S38.1 图像服务](s38a/README.md) · [S38 固定色块](s38/README.md) · [实测结论](../docs/studio-s38.md)

[S37.1 固定工作区](s37a/README.md) · [低内存测试](s37a/io/README.md)

[S37 机身与发布验证](../docs/studio-s37.md) · [实测](../private/organization/s37-tests/field.html) · [源码](../firmware/s37/README.md) · [研究](../research/s37/README.md)

[S36.1 机身修订](s36a/README.md) · [S36 调色与采样](s36/README.md) · [测试与操作](../docs/studio-s36.md) · [实机记录](../private/organization/s36a-tests/README.md)

[S35.1 历史版](s35a/README.md) · [S35](s35/README.md) · [操作](../docs/studio-s35.md) · [构建](../build/README.md) · [版本目录](../docs/versions.md)

[S35.1 采样条件](s35a/window.inc) · [原厂换址复现](../research/s35/field/passes.py) · [S35.1 升级工具](s35a/transition.py) · [机身验证](../private/organization/s35a-tests/README.md)

| S35 项目 | 入口 |
|---|---|
| 基于 S34 的构建 | [构建器](../tools/build_link.sh) · [增量修改](s35/apply.py) · [升级工具](s35/transition.py) |
| Test+ 专项观察 | [通道与像素](s35/probe/watch.inc) · [任务采样](s35/probe/heap.inc) · [文件缓存](s35/cache/cache_counts.inc) · [报告格式](s35/probe/storage.h) |
| 离线测试 | [原厂 JPEG 研究](../research/s35/README.md) · [缓存测试](../research/s35/cache/check.py) · [整机回归](s35/tests/suite.py) |

S35 沿用 S34 的小堆分类，在同一任务阶段增加原厂缓存列表读数。低 16 位为 CacheList，高 16 位为 CreateList。只有该阶段已采样且值不为 `0xffffffff` 时才能解读。空列表与缺测分开记录。[校验条件和局限](../research/s35/cache/README.md)

## S34 基线

[S34 · 小堆分类与通道观察](s34/README.md) · [操作](../docs/studio-s34.md) · [构建](../build/README.md) · [版本目录](../docs/versions.md)

| 开发内容 | 入口 |
|---|---|
| 在 S33 源树上构建 S34 | [构建器](../tools/build_link.sh) · [增量修改](s34/apply.py) · [升级计划](s34/transition.py) |
| 机内只读观察 | [通道采样](s34/probe/watch.inc) · [分阶段快照](s34/probe/heap.inc) · [记录格式](s34/probe/storage.h) |
| 离线验证 | [DIGIC 5 彩色 JPEG 研究](../research/s34/README.md) · [ARM 内存测试](s34/heap/test_arm.py) · [整机回归](s34/tests/suite.py) |
| 常规显影 | [沿用 S33 软件内核](s33/accel/) · [CR2 读写](s32/io/README.md) |

## S34 小堆统计

[六张实拍](../private/organization/s34-tests/README.md)在拍摄阶段的小堆净增合计 3,104 字节，平均每张 517.3 字节。分类变化符合[三项文件缓存模型](../research/s34/memory/README.md)。五张联机样本从佳能任务完成到显影空闲的净增都是零。S34 只按分配类型归类，列表计数从 S35 开始提供。

[统计函数](s34/heap/heap_owned.inc)仅面向 700D 1.1.5。它在任务上下文中读取原厂小堆，交叉检查链接器给出的下界、已知上界、启动时登记的内存区和分配器头。每遍最多检查 640 个块，按块长前进。空闲链指针只参与核对。两遍的 16 个计数一致且各项总数相符时才发布。布局异常、超出步数或两遍不一致时返回失败，调用方以 `valid=0` 表示缺测。

| 数组下标 | 含义 |
|---|---|
| 0～2 | 可用字节数、已用块数、已用字节数 |
| 3～8 | MemSuite、MemChunk、其他三类各自的块数与占用字节数 |
| 9～10 | 空闲块数、最大空闲块字节数 |
| 11～14 | 其他类中占用 ≤40、48、56、64～80 字节的块数 |
| 15 | 位 0 和位 1 分别表示两个目录分配表是否使用原生 malloc/free |

字节数包含分配头、对齐和吸收的尾隙。分类依据是已分配块的签名和大小，只能判断对象类型线索。计数一致也无法排除两次检查之间发生等量分配和释放。单凭这些数据无法确认泄漏或定位持有任务。机身不导出指针和内存内容。

在 WSL 工程根目录运行 `python3 -B firmware/s34/heap/test_arm.py --virtual`。测试在 Unicorn 中执行原厂分配器、对象构造函数和 S34 的统计代码，检查空闲合并、尾隙、错误布局、两遍不一致和输出边界。最后暂停临时 QEMU 虚拟机，用仪表待机时的分配状态核对计数，全程离线。

## S33 基线

[S33 机身程序](s33/README.md) · [操作](../docs/studio-s33.md) · [本机验证](../private/organization/s33-tests/README.md)

| 开发内容 | 入口 |
|---|---|
| 在 S32 源树上构建 S33 | [构建器](../tools/build_link.sh) · [增量修改](s33/apply.py) · [联机升级](s33/transition.py) |
| 常规软件显影 | [软件内核](s33/accel/) · [沿用的 CR2 读写](s32/io/README.md) |
| 小堆与回调 | [原理和复测](s33/heap/README.md) · [分段采样](s33/probe/heap.inc) · [ARM 测试](s33/heap/test_arm.py) |
| DIGIC 5 与整机验证 | [硬件研究](../research/s33/README.md) · [只读观察](s33/probe/watch.inc) · [整机套件](s33/tests/suite.py) |

## S32 基线

[S32 机身程序](s32/README.md) · [操作](../docs/studio-s32.md) · [本机验证](../private/organization/s32-tests/README.md)

| 开发内容 | 入口 |
|---|---|
| 在 S31 源树上构建 S32 | [构建器](../tools/build_link.sh) · [增量修改](s32/apply.py) · [联机升级](s32/transition.py) |
| JPEG、调色和 CR2 | [软件内核](s32/accel/) · [双页读写](s32/io/README.md) |
| DIGIC 5 | [硬件研究](../research/s32/README.md) · [拍摄时观察](s32/probe/watch.inc) |
| 回归与对照 | [整机套件](s32/tests/suite.py) · [CR2 实拍重放](s32/io/test.py) · [S31 机内记录](../private/organization/s31-tests/README.md) |

## 以前版本与共用基础

[S31 · 长期单拍授权与显影](s31/README.md) · [实机试拍](../docs/studio-s31.md) · [许可条件](s31/permit.inc)

[S30 至 S30.2 · 长期联机和实机调试](s30/README.md) · [USB 操作](../docs/studio-s30.md)

[S29.2 Studio Link](link/README.md) · [协议与机身端](link/ptp/) · [电脑端](../studio-link/README.md) · [实拍](../private/organization/s29b-field/README.md)

基础版 [S29.1](s29a/README.md) 改进回放时内存归还与诊断。核心、符号表与模块配套更新。[版本导航](../docs/versions.md) · [发布清单](s29a/release.sha256) · [验证](../private/organization/s29a-tests/README.md)

上一版 [S29](s29/README.md) 是 S28 的可选机内观察扩展。[原厂处理研究](../research/s29/README.md) · [S28 实机](../private/organization/s28-field/README.md)

基础版 [S28](s28/README.md) 优化 JPEG、调色、分批 CR2 和队列节拍。[操作和回退](../docs/studio-s28.md) · [S27 实测](../private/organization/s27-field/README.md) · [验证](../private/organization/s28-tests/README.md)

上一版 [S27](s27/README.md) 调整常驻内存、分段 LUT、自动任务等待和 JPEG 热点。[操作和回退](../docs/studio-s27.md) · [实机基准](../private/organization/s26-field/README.md) · [验证](../private/organization/s27-tests/README.md)

[S26](s26/README.md) 更新 ARM 编解码、渲染、扇区读写与双段工作区。[操作和回退](../docs/studio-s26.md) · [实机基准](../private/organization/s25-field/README.md) · [发布验证](../private/organization/s26-tests/README.md)

上一版 [S25](s25/README.md) 更新 JPEG 编解码、调色、CR2 读写和复核，支持可选的双张调度与读写上限。[操作与回退](../docs/studio-s25.md) · [成片比对](s25/accel/README.md) · [实拍速度](../private/organization/s24-field/README.md)

[S24](s24/README.md) 加入显影中心、取景选片、个人布局、场景与快捷交接。[操作](../docs/studio-s24.md) · [显示](s24/display/README.md) · [取景](s24/LIVE.md) · [任务](s24/src/lab/README.md) · [实验](s24/experiment/README.md)

[S23](s23/README.md) 把机内代码按七项职责放在 [src](s23/src/) 下。处理低内存下的曜黑光圈、Q 切换展架，以及配对显影、恢复和完成复核。[实机验收](../docs/studio-s23.md) · [任务文件说明](s23/src/storage/README.md)。

[S22](s22/README.md) 合并 700D 适配补丁，统一前后台调度、显示提交、内存记账、参数确认和本机诊断。[实机验收](../docs/studio-s22.md)。

[S21](s21/README.md) 保持 CR2 预览原始起点，支持自动任务重启恢复、原生回放暂停和十款配方校准。[操作与异常恢复](../docs/film-s21.md)。

[S20](s20/README.md) 为历史版本。将主预览追加到文件尾可能造成佳能目录任务内存不足，请勿恢复这种布局。

[S19](s19/README.md) 仅在选卷时开启增强预览，普通取景交给佳能。可选佳能原生或持续增强。[操作说明](../docs/film-s19.md)。

[S18](s18/README.md) 将 PLAY 交回佳能，保留 RAW+JPEG、同名进阶 JPEG 和基础备份。[机身操作](../docs/film-s18.md)。

[S17](s17/README.md) 改为主图解码和 720 × 480 全屏回放，支持 1:1 检查细节。[机身操作](../docs/film-s17.md)。

[S16](s16/README.md) 包含统一调度与显示交接、十卷取景、JPEG 加速和机内相册。[相机按键与取景](../docs/film-s16.md)。

[S15a](s15a/README.md) 修复了 LUT OK 后 PLAY 意外退回仪表的路径。保留 S15 的显影及原版模块。

[S15](s15/README.md) 重做查看器内存和显示保护，按事件启动显影，按主题回收资源，增加性能监测，优化中文、模块回调与 ARM 图像内核。

[S14](s14/README.md) 优化逐行调色和 JPEG 编解码，增加同步生成的回放缓存。

[S13](s13/README.md) 减少模块常驻内存，增加低内存显影和分阶段错误记录。

[S12](s12/README.md) 加入拍摄优先的显影队列、暂停恢复和已完成 JPEG 查看器，优化全图显影速度。

[S11](s11/README.md) 接入拍后回看、十组 LUT、JPEG 显影与原图备份。

[S10](s10/README.md) 增加三套快调面板、用户风格绑定和独立的[取景调色实验](s10/experiments/README.md)。

[S9](s9/README.md) 在 S8 上增加独立画布、仪表主题快捷入口与逐档叶片。入口脚本为 [apply_s9.py](../tools/apply_s9.py)。

开发 S8 时从 [s8/src/panel.inc](s8/src/panel.inc) 查看仪表绘制，从 [panel_picker.inc](s8/src/panel_picker.inc) 和 [panel_preview.inc](s8/src/panel_preview.inc) 查看主题选择与预览。菜单项和中文文案分别在 [theme-menu.patch](s8/theme-menu.patch) 和 [theme-labels.txt](s8/theme-labels.txt)。

| 主题 | 对应画面 |
| --- | --- |
| A · 曜黑光圈 | 光圈叶片 |
| C · 柯达暗房 | 随选片变化的胶卷 |
| E · 冰蓝航迹 | 山脊与蓝色仪表 |

S8 保留原有仪表。主题资源 [dials.dat](s8/dials.dat) 和布局索引 [panel_meta.h](s8/src/panel_meta.h) 由同一次运行 [s8_assets.py](../tools/s8_assets.py) 生成，改图后要同时更新并重新构建。

## 各版共用哪些文件

[构建脚本](../tools/build.sh) 每次从上游源码归档开始，按目标版本合并以下文件。旧目录仍有正在使用的依赖，修改共用文件时应同时检查旧版。

| 起始版本 | 目录 | 主要内容 |
| --- | --- | --- |
| ZH1 | [assets](assets/) · [patches](patches/) · [overlay](overlay/) · [labels.txt](labels.txt) | 初始字库、词条、语言切换、绘制及许可 |
| S2 | [studio](studio/) | 通用菜单与拍摄工具。S2 使用自己的仪表补丁，后续版本从 S3 仪表补丁开始。 |
| S3 | [s3](s3/) | 仪表、取景控制和[十款胶片](s3/stocks.json)。`rolls.dat` 仅 S3 使用。 |
| S4 | [s4](s4/) | 胶卷展架与列表，后续版本共用 `shelf.dat` |
| S5 | [s5](s5/) | 胶片页嵌入菜单，主拨轮换卷，左右键换栏目 |
| S6 | [s6](s6/) | 仪表刷新、触控返回、Av 档取景按键与胶片引擎 |
| S7 | [s7](s7/) | 从其他栏目切到胶片时的过渡修正，沿用 S6 语言资源 |
| S8 | [s8](s8/) | A、C、E 仪表主题、选择器、图块与补充字形 |
| S9 | [s9](s9/README.md) | 显示页保护、光圈逐档变化与快捷页主题选择 |

下一步可查阅[构建与测试](../tools/README.md)、[构建输出](../build/README.md)和[源码与许可](NOTICE.md)。机身 ROM、个人设置、照片和原厂升级包留在本机，均不随这些源码分发。
