# Studio 历次开发记录与操作笔记

本页收录从旧首页移来的阶段记录，包含当时的实机结论、主题操作和回退说明。部分记录仅指向本地样本、构建产物和海报，仓库不含这些文件。请以 [S39 说明](studio-s39.md) 和[构建指南](BUILD.md)为准。

## S38.1 历史记录

[实机对比图](../private/organization/s38a-tests/field.html) · [测试结论](../docs/studio-s38.md) · [原厂图像服务](../firmware/s38a/README.md) · [编解码研究](../research/s38/README.md) · [控制台](../studio-link/Remote.cmd) · [后续计划](../docs/studio-next.md)

**S38.1 曾通过机内色块验证。** 相机独立解码 160 × 120 JPEG，修改亮度和色度后重编码。电脑回读验证了调色后全部 38,400 个样本。重启后 37 项文件与清单相符，8 份旧日志未变，队列为空。日常全尺寸显影继续使用软件 JPEG，保持配方和照片发布规则。试验仅按需执行，测试后须正常关机再开机释放常驻内存。

## S37.1 日常显影基线


[逐张实测](../private/organization/s37-tests/field.html) · [操作与验证](../docs/studio-s37.md) · [控制台](../studio-link/Remote.cmd) · [构建](../build/README.md) · [DIGIC 5](../research/s37/README.md) · [下一步](../docs/studio-next.md)

**S37.1 的历史实测与代码。** [机身源码](../firmware/s37a/README.md) · [对齐写入对照](../private/organization/s37a-tests/io/field.md) · [实拍整图对照](../research/s37/color/field.md)。正常拍摄使用软件 JPEG。机身可在专项试拍时对照原厂编解码的真实像素。原厂任务的安全取消和排空仍未解决，未启用自主硬件提交。

**[S36.1 基线](../docs/studio-s36.md)**　[调色与编码观测](../private/organization/s36-tests/field.html)

**S35.1 历史基线。** [实测报告](../private/organization/s35-tests/field.html) · [S35.1 复核](../private/organization/s35a-tests/README.md)。S35 普通三张平均 52.998 秒，未测得提速。S35.1 更新原厂上下半幅的观测方法。 沿用 S34 的日常显影流程。[三张原片全图验证](../research/s35/bridge/README.md)。 Test+ 的专项试拍可按 128 个位置比对 R28 与 W18 → R25 的画面采样，配合[原厂文件缓存计数](../research/s35/cache/README.md)追踪小堆变化。佳能 JPEG 编解码的启动和停机在电脑端离线验证。[机内实现](../firmware/README.md) · [本机验证记录](../private/organization/s35-tests/README.md)

**[S34 实拍基线](../docs/studio-s34.md)**　3215～3220 六张通过核验。 [分段耗时与通道图表](../private/organization/s34-tests/field.html)　常规单拍三张平均 52.876 秒。沿用 S33 的软件显影流程。S34在电脑上分别验证佳能彩色 JPEG 解码与编码，在机身上只读记录 [DIGIC 5 各通道活动](../firmware/s34/probe/watch.inc)和[原生小堆分配情况](../firmware/README.md#s34-小堆统计)。硬件编解码尚未接入日常显影。[整机回归](../firmware/s34/tests/suite.py) · [本机验证记录](../private/organization/s34-tests/README.md)

**[S33 实拍基线](../docs/studio-s33.md)**　[3210～3214 五张](../private/organization/s33-tests/README.md)都完成显影，三张普通单拍平均 51.367 秒。拍摄后小堆可用空间平均减少 523.2 字节，变化发生在显影之前。[分段计数与回调](../firmware/s33/heap/README.md) · [通道记录](../research/s33/README.md) · [观察代码](../firmware/s33/probe/watch.inc) · [机内实现](../firmware/s33/README.md)

**S32 已在 700D 实机验证。** 3205～3208 全部显影成功，三张普通试拍平均 53.478 秒。[对照记录](../private/organization/s32-tests/README.md)列出曝光差异和读写波动。

**[S32 基线](../docs/studio-s32.md)** 以相同原片对照软件内核，CR2 合并同一块内存中的连续读写，保留整份候选的回读检查。查实际用时请看[本机验证](../private/organization/s32-tests/README.md)，查文件请求次数与边界条件请看[双页读写](../firmware/s32/io/README.md)。

**联机授权沿用 S31。** 需要反复联调时，先在机身启用 Upload+，再到「调试 → USB 试拍」按 SET，显示 Test+ 后保存设置。连接和开机都不会自动拍照。Test+ 允许连接的主机多次请求单拍，请只连接可信电脑。结束后在同一项再按 SET 撤销，保存设置并在重启后复查。

<details><summary>S31 与之前版本的联机记录</summary>

两次独立构建的 [87 项文件](../private/organization/s31-tests/repro.sha256)全部一致。[75 项电脑端离线测试](../private/organization/s31-tests/desktop.log)与 [13 项整机仿真](../firmware/s31/tests/README.md)均通过。[S31 实机记录](../private/organization/s31-tests/README.md)确认长期授权跨重启有效，同一次接线分别拍摄的 3201、3202 均完成显影，CR2 主预览与进阶 JPEG 一致。

**S30.2 实机联调已完成离屏导航和一次单拍。** 700D 重启后长期 Upload+ 有效，USB 回读的 37 项程序文件与发布包一致。机身绘制并传回 5 帧 720 × 480 的界面，电脑可切换栏目、移动选项。此次接线时 `screen=0`、`locked=95`，尚未确认机身液晶显示和原生 PLAY 响应。[实测记录](../private/organization/s30b-tests/README.md) · [离屏仪表](../private/organization/s30b-tests/live/01-dash-202410-035604.png) · [胶卷展架](../private/organization/s30b-tests/live/03-right-202411-107045.png)

通过佳能 EDSDK 触发单拍，3199 使用 Fuji Velvia 50，机内显影用时 **55.123 秒**。经 USB 读回后，进阶 JPEG 与 CR2 主预览解码后的像素完全一致。该次结果仅覆盖这一张，S31 的试拍流程见[本版实测](../docs/studio-s31.md)。

当时用读卡器从 S30 直接升级至 S30.2。[写卡后 37 项程序文件核对一致](../private/organization/s30b-tests/after.log)。[S30.1](../private/organization/s30a-tests/README.md) 仅完成 USB 暂存和回读，未在实机安装。

从 S30.2 开始，如果传输后重启，进入「调试 → USB 更新」按一次 SET，可重新检查卡上完整的暂存包。核对电脑给出的本次 12 位码后再确认安装。重启不会自动安装。遇到暂存问题时可查看联机状态中的 `io` 诊断值。

S30.2 中，保存的 Upload+ 对接入相机的所有 USB 主机有效。画面、导航和单拍另需机身本次开机许可。[S30.2 授权说明](../docs/studio-s30.md)

**S29.2 · USB 联机开发**　[调试中心](../studio-link/README.md) · [连接与回退](../docs/studio-s29b.md) · [实机联调](../private/organization/link-tests/README.md) · [15 张 Portra 400 实拍日志](../private/organization/s29b-field/README.md)

这台 700D 已通过 Windows 原有 WPD 与 WIA 接口读回记录。S29.2 仅支持限时模式。调试时先在机身打开「调试 → USB 联机 → Read」，退出菜单后接线，用 WPD 下载日志、备份或比对 37 个程序文件。拍摄或回放前先停轮询、等传输结束再拔线。

</details>

**Canon EOS 700D · 1.1.5 · 中文 Magic Lantern**　[离线工程首页](../index.html) · [版本目录](../docs/versions.md) · [打开 Studio Link](../studio-link/Start.cmd) · [工程与 WSL 空间整理](../private/organization/storage-cleanup/README.md)

| 用途 | 常用入口 |
|---|---|
| 拍照 | [操作说明](../docs/README.md) · [十卷暗房](../design/film-lab/index.html) · [仪表与菜单](../previews/README.md) |
| 虚拟机 | [启动 700D](../emulation/Start-700D.cmd) · [直达胶片](../emulation/Start-Film.cmd) · [测试按键](../emulation/README.md) |
| 开发 | [S35.1 固件](../firmware/s35a/README.md) · [USB 试拍](../docs/studio-s31.md) · [电脑端](../studio-link/README.md) · [构建与版本](../build/README.md) · [研究](../research/s35/README.md) |
| 本机验证 | [S35 记录](../private/organization/s35-tests/README.md) · [S34 记录](../private/organization/s34-tests/README.md) · [S33 实拍](../private/organization/s33-tests/README.md) · [S32 记录](../private/organization/s32-tests/README.md) · [S31 联机与实拍](../private/organization/s31-tests/README.md) · [原厂编辑故障](../private/organization/s29-field/README.md) · [备份与回退](../private/README.md) |

**S29.1 日常拍摄版**。原生 PLAY 按需归还显影占用的拍摄内存，退出后优先重做未提交的那张 JPEG。普通半按保留进度。默认关闭可选诊断。仿真只验证了原厂编辑的读图与解码入口，暂停在拍摄卡上试另存 M 与创意滤镜。

<details><summary>S29 与 S28 历史背景</summary>

**首次实机回读。** [调整尺寸另存 M 遇到资源管理器断言](../private/organization/s29-field/README.md)。暂停实卡编辑测试，日常使用请先关闭 JPWatch 并正常重启。

**S29 原厂 JPEG 与 EDMAC 观察版。** [机内启用与四项操作](../docs/studio-s29.md) · [S28 六张实拍](../private/organization/s28-field/README.md) · [耗时图](../private/organization/s28-field/speed.html) · [研究结论](../research/s29/README.md) · [后续开发](../docs/studio-next.md#s29-原厂图像处理研究)

[可选模块](../firmware/s29/README.md)默认关闭，保留 S28 的启动程序、正常显影和日志格式。[本轮核验](../private/organization/s29-tests/README.md) · [S29 发布包](../build/700D.115-s29/)

**Canon EOS 700D · 原厂 1.1.5 · 中文 Magic Lantern**　[S28 实机验收](../docs/studio-s28.md) · [新拍 CR2 预览与恢复](../docs/film-s21.md) · [取景设置](../docs/film-s19.md) · [开发与验证](../firmware/s28/README.md) · [CR2 预览试验](../docs/research-cr2-s19.md) · [固件与恢复研究](../docs/research-700d-rom-s19.md)

**S28 优化显影与排队体验。** [S27 九张实拍复核](../private/organization/s27-field/README.md) · [交互耗时图](../private/organization/s27-field/speed.html) · [新版本操作与回退](../docs/studio-s28.md)

上次三个待办、六张连拍均已完成。新拍平均工作时间 62.47 秒。S28 对同一批九张优化 JPEG、光晕、锐化与分批文件读写。ARM 图像处理指令槽减少 3.58%，JPEG 保持逐字节一致。实际耗时以新拍日志为准。[JPEG](../firmware/s28/accel/README.md) · [胶片](../firmware/s28/color/README.md) · [CR2](../firmware/s28/io/README.md) · [内存](../firmware/s28/memory/README.md)

</details>

## 日常设置

垃圾桶键 → 快捷 → 偏好设置。「CR2 对齐读取」，默认开，可关掉单独对比。读写分块建议自动。「逐张完成」先完成第一张的配对回放，「连拍优先」可先出两张独立 JPEG。

从「快捷」进入**显影中心**，看排队、预计剩余时间，暂停、继续或按张处理。用**场景与收藏**切换三套拍摄配置，在**个性化**调整 Q 六格、快捷顺序和极简仪表。拍照取景选卷时按住左键看基础色，右键隐藏信息。[沿用的操作图](../previews/s24/README.md) · [S24 五张 C200 实拍](../private/organization/s24-field/README.md) · [实测与仿真](../private/organization/s28-tests/README.md) · [阶段计划](../docs/studio-next.md)

装卷后用 **RAW + 大优 JPEG** 和 sRGB 拍摄。S28 默认开启「快捷」→「偏好设置」→「CR2 胶片预览」。进阶图使用原厂主预览起点，修正旧版可能引起佳能启动目录错误的布局。原生 **PLAY** 可以读取进阶主预览，缩略图和缓存仍可能显示基础图。**CR2 文件发生变化，传感器数据保持原样，未改的原件另存于 ML/FILM/BACKUP**。实机仍需试拍、重启并检查回放。

**S28 会先保存自动任务的来源与配方记录。** 若无法安全登记，保留基础照片。回放暂停处理，退出后继续。关机中断后，回到待机可重做中断帧或只补 CR2。[拍摄步骤、异常恢复与注意事项](../docs/film-s21.md) · [外拍修复清单](../private/organization/s21-inspect/README.md) · [十款校准和 C200 实拍对照](../firmware/s21/experiment/README.md)

[S21 四张实拍计时图](../private/organization/s21-field/speed.html) · [JPEG、CR2 与 RAW 逐张复核](../private/organization/s21-field/README.md) · [下一代系统规划](../docs/studio-next.md)

默认使用**仅选卷**。拍照 1× 取景时长按 SET，出现选卷条后松开，再用拨轮切换十卷。LV+ 表示正在使用增强预览。按 SET 确认或 MENU 取消后恢复佳能取景。要切换模式，进入「快捷」→「偏好设置」→「取景胶片调色」。完整配方在拍后处理。三套仪表、Q 六格、四向选择和配套模块继续保留。

**性能监测**　从快捷页向左切换到「调试」（出现「已修改」栏目时会多经过一页），选择「系统性能监测」，按 SET。转动拨轮更新各项读数。[读数、截图与实测方法](../docs/film-s15.md#监测页)

## 如果拍完后出现显影错误

`JPG OK` 表示进阶 JPG 成功，但 CR2 未更新。`RAW !` 表示应停拍并[检查原件与备份](../docs/film-s21.md#异常恢复)。日志中 `raw=1` 表示 CR2 主预览已更新。

先记下仪表上的 `LUT E##`，退出拍摄或回放后到胶片页看说明。正常关机后查看 `ML/FILM/S28.LOG` 及后续分段（[解析工具](../tools/s28_log.py)）。见[错误码和实机测试](../docs/film-s15.md)。当 JPEG 也需要借用拍摄内存时，进入佳能菜单或取景后可能需要从头重算当前一张。继续拍照会暂停并保留进度。

## 装卷拍摄

1. 使用 P、Tv、Av 或 M，sRGB，JPEG 或 RAW+JPEG。按垃圾桶键进入胶片页，用主拨轮选卷，按 SET 装卷，确认「自动开」。
2. 可以接着拍。仪表上的 `35% +3` 表示当前一张约 35%，后面还有三张。队列最多等待 32 张。佳能缓冲、编号变化和卡速限制实际连拍。自动显影中按 PLAY 进入佳能回放会暂停处理，退出回放并松开快门后继续。若 S29.1 归还了拍摄池，未完成的 JPEG 会从头处理。
3. **最好等走完 LUT 和 CR2 两段，队列清空、卡灯熄灭后正常关机。** 如需提前离开，请使用电源开关，切勿强制断电。记录成功的自动任务可在重启后恢复，手动任务和未记录成功的照片不保证恢复。
4. 删除或编辑前先等显影完成。单张取消请用显影中心。也可在胶片页按缩小键取消在办和等待任务，空闲时该键切换自动显影。佳能删除配对照片可能同时删除 JPG 和 CR2。
5. `DCIM` 同名 JPG 是进阶图，`ML/FILM/BACKUP` 保留拍摄时带照片风格和白平衡偏移的基础胶片图。成功更新 CR2 时同目录保存完整原始 CR2。S28 不写回放缓存。

[原生回放与异常恢复](../docs/film-s18.md) · [开发与测试结果](../firmware/s18/README.md) · [仿真成片](../private/emulation/s15-auto-d1tnjxyu/DCIM/100CANON/IMG_0001.JPG)

[试用快调面板](../previews/s10/index.html) · [胶片暗房](../design/film-lab/index.html) · [十款 LUT](../design/film-lab/Studio-700D-LUTs.zip) · [机内调色指南](../docs/film-s10.md) · [虚拟 700D](../emulation/Start-700D.cmd) · [直达展架](../emulation/Start-Film.cmd) · [分享图库](../previews/s8/posters.html) · [文档](../docs/README.md)

## 从待机按 Q

| A 曜黑光圈 | C 柯达暗房 | E 冰蓝航迹 |
| --- | --- | --- |
| [![A 六格](../previews/s10/screens/A-q.png)](../previews/s10/index.html#A-q) | [![C 六格](../previews/s10/screens/C-q.png)](../previews/s10/index.html#C-q) | [![E 六格](../previews/s10/screens/E-q.png)](../previews/s10/index.html#E-q) |
| ![A 拨轮调 ISO](../previews/s10/screens/A-iso.png) | ![C 照片风格](../previews/s10/screens/C-style.png) | ![E 白平衡](../previews/s10/screens/E-wb.png) |

上图为 700D 整机仿真截图。虚拟机未接镜头，所以光圈、自动对焦或焦距可能显示横线。

1. 使用 P、Tv、Av 或 M 档，在相机内屏上选择 A、C 或 E。待机按 **Q** 进入六格。默认上排是 ISO、白平衡、AF，下排是画质、驱动模式和曝光补偿。
2. **方向键选格，快门旁拨轮直接预选**，也可先按 SET 展开。按 **SET** 确认并等机身回报，回到六格。**MENU** 取消本次预选或返回，**Q** 退出。半按快门返回拍摄。可直接按 PLAY 或实时取景键离开弹窗。已确认的值不会因退出而撤销。
3. 从第一排再按上，可选当前模式允许的曝光项。Av 调光圈，Tv 调快门，M 用左右键在这两项间切换，向下回六格。P 档没有额外曝光项，M 档曝光补偿不可调。变焦后光圈范围若变化，请重新选择再确认。
4. AF 和画质由佳能确认。在对应的选择页按 SET，AF 转原厂对焦选择，画质转原厂 Q 页，再手动选画质。镜头在 MF 或无镜头时不能切 AF。弹窗不改变 RAW 记录格式。

## 从待机直接按方向键

| ↑ 上 | ← 左 | ↓ 下 | → 右 |
| --- | --- | --- | --- |
| 白平衡 | 单拍、连拍或自拍 | 照片风格 | 自动对焦 |
| ![日光](../previews/s10/screens/A-wb.png) | ![驱动](../previews/s10/screens/C-drive.png) | ![风格](../previews/s10/screens/E-style.png) | ![无镜头](../previews/s10/screens/A-af.png) |

直接进入的可调项用拨轮预选，SET 确认后直接返回仪表。菜单和取景里的方向键仍沿用原来的功能。「经典」和佳能仪表不接管快捷键。

## 胶片调色

展架用主拨轮换卷，**INFO** 循环切换默认、U1、U2、U3。按 **SET** 装入。用户风格需先在相机中准备好，原来的默认配方仍保留。绑定可与取景选片共用，未更改任一佳能风格内部参数。详见[十款机内参数建议和佳能注册流程](../docs/film-s10.md)。

[电脑暗房](../design/film-lab/index.html)可拖动九点曲线，调节高光和暗部颜色、六区颜色映射、饱和度、锐度、颗粒和光晕。可载入本地 JPG，导出 JPG 或 33³ LUT。S28 沿用 S21 的调色方案，使用该暗房的十组默认值并校准节点间的颜色映射。自定义调节不会自动同步到相机，颗粒、锐化和光晕由机内程序另算。样片为已有原片的电脑基础显影，模拟风格未做实拍底片标定。

## S8 仪表分享图

[![三款 S8 竖版仪表海报](../design/Studio-700D/preview-S8.jpg)](../design/Studio-700D/Studio-700D-all/index.html)

[A 曜黑光圈](../design/Studio-700D/Studio-700D-all/share/10-black-iris-3059.jpg) · [C 柯达暗房](../design/Studio-700D/Studio-700D-all/share/11-film-lab-3023.jpg) · [E 冰蓝航迹](../design/Studio-700D/Studio-700D-all/share/12-blue-ridge-2977.jpg) · [三张原图与署名包](../design/Studio-700D/packages/Studio-700D-S8-dashboards.zip)

上图由原片电脑试色、机身摄影和 S8 仿真屏幕合成。四项镜头与曝光读数对应各自原片，其余状态是演示输入。另有[横版机背图与原胶片系列](../design/Studio-700D/README.md)。分享时请附上[署名与许可](../design/Studio-700D/Studio-700D-all/Credits.txt)。

## 目录导航

| 路径 | 用途 |
| --- | --- |
| [docs](../docs/README.md) | 初装参考、[十款配方与取景操作](../docs/film-s3.md)、ZH1 至 S21 历史记录 |
| [design](../design/README.md) | 可分享成片、压缩包、五款概念图与制作源文件 |
| [previews](../previews/README.md) | S10 试快调，S9 试叶片，S8 试三款仪表，S6 练菜单与选片 |
| [emulation](../emulation/README.md) | 启动整机仿真与回归测试，旧版入口在 [versions](../emulation/versions/README.md) |
| [firmware](../firmware/README.md) | 固件补丁、界面源码、字库、胶片与仪表资源 |
| [tools](../tools/README.md) · [build](../build/README.md) | 构建和验证脚本、各版本输出与 ARM 绘制样本 |
| [scripts](../scripts/README.md) · [vendor](../vendor/README.md) | Lua 示例和本机上游依赖 |
| [private](../private/README.md) | 仅留本机的备份、回退、设置、仿真记录和相机转储 |

## 切换仪表

1. 在普通拍照待机下按垃圾桶。若有开发版提示，阅读后按方向键继续。
2. 按默认顺序从快捷第一行向上两次到 **仪表主题**。也可从「偏好设置」进入。请保持 **拍摄仪表** 为「现代」。
3. 按 SET，转快门旁的主拨轮，看到喜欢的款式后按 SET，再按垃圾桶退出。正常关机保存。内屏拍照待机、现代菜单下可边转边看主题预览。
4. 「经典」恢复 S7 的魔灯仪表。「拍摄仪表」选「佳能」可直接使用原厂界面。待机时点一下屏幕也可暂时使用佳能触控。

| [A 曜黑光圈](../previews/s8/screens/A.png) | [C 柯达暗房](../previews/s8/screens/C.png) | [E 冰蓝航迹](../previews/s8/screens/E.png) |
|---|---|---|
| ![A](../previews/s8/screens/A.png) | ![C](../previews/s8/screens/C.png) | ![E](../previews/s8/screens/E.png) |
| 默认款。S9 按不同回报值改变叶片，光圈数值按机身回报显示。 | 卷身、三色带和光圈栏按实际生效的胶片联动。无配方时显示 EOS 700D。 | 蓝色山景和三列参数。Av 标记光圈，Tv 标记快门。 |

上图是 S8 的 **720 × 480 仿真输出**，使用模拟镜头和曝光输入。机身显示真实数据。叶片动画是示意，未接镜头时光圈显示两道短线。刻度显示曝光补偿，不是模拟测光读数。[互动网页](../previews/s8/index.html)可用 A / C / E 或 1–3 选主题，上下键试四组参数，方括号浏览 C 的十款胶卷。网页不改相机。虚拟机本身未接镜头，使用临时卡。

S28 继续沿用从拍摄仪表到快捷页再到胶片页的切换逻辑。左右键切栏目，等胶片页出现再转拨轮换卷。实机建议在 Av 档分别拨动三档光圈，试一次 Q 和触控返回，再按垃圾桶、右键进入胶片页，确认切换无闪烁。

## 在 Av 档试胶片

1. 拍照模式进入 **1 倍实时取景**，松开快门。长按 SET 约半秒，等顶部出现「请选择胶片」，松开 SET。此时不改配方。
2. 转动快门旁的拨轮，或用上下键换卷。留意选卷条上的 LV+ 或 BASE。建议先对比 Gold 200 和黑白 Tri-X 400。在 Gold 200 上向前一格可循环到 Tri-X。
3. 按 **SET 保留**，或 **MENU 取消**。等选片条消失后再拍摄、退出取景、录像或关机。普通取景下拨轮仍调曝光。长按入口闲置约 30 秒会退出。
4. 备用入口是在拍照实时取景中按垃圾桶，进入「胶片模拟」，选择一款胶片后按蓝色 **▶ 回放键**。展架和列表都支持，直接预览选中的胶片。即使关闭「取景拨轮选片」，这个入口也可用。该入口保持到确认、取消或被其他操作中断。

| 取景中的胶片栏 | 等待选片 |
| --- | --- |
| ![回放键入口](../private/emulation/archive/s8/s8-av-d_8hrluu/roll.png) | ![长按 SET](../private/emulation/archive/s8/s8-av-d_8hrluu/armed.png) |

以上为 S8 虚拟相机示例。仿真机没有传感器场景，灰色区域在机身上是取景画面。网页使用示意试色，不能用来判断实际颜色。配方设置照片风格和两轴白平衡偏移，不主动改动 ISO 或曝光。JPEG 及 RAW 内嵌预览会体现风格，RAW 感光数据不套色。中断预览后如提示恢复失败，请检查机身设置，必要时到胶片页「全部」末项按 SET 恢复首次使用前的照片风格和白平衡偏移。

## 待机与菜单

- **轻触仪表**会临时让出给佳能。约 2.5 秒后，在佳能待机页恢复自定义仪表。半按快门可提前结束等待。真正的 Q、回放、警告等页面需先退出。光圈、快门、ISO 和曝光补偿变化时优先只刷新变化区域。
- **垃圾桶键**在内屏普通拍照待机、现代风格并设置为快捷首页时，直接打开快捷页。按方向键选择，按 SET 进入。此页拨轮可能仍由佳能控制，进入胶片页后再转拨轮。若出现开发版提示，阅读后按方向键继续。首次切入其他栏目或退出时仍可能有短暂过渡。
- **胶片栏目**仍用左右键切栏目，拨轮换卷，上下键切分类，Q 在列表和展架之间切换。列表支持上下键和拨轮选择。仅浏览不会加载配方，在栏目内按 SET 直接应用。
- **电脑预览**可在[取景交互网页](../previews/s6/index.html)按 V 后长按 Enter，或在[虚拟机](../emulation/README.md)按 L 后长按空格。两者都支持方括号和上下键。

## 备份与回退

[升级前 S30 的 37 项程序备份](../private/studio-link/backups/20261222-200652-748832/manifest.json) · [读卡器备份](../private/organization/s30b-tests/reader/) · [操作与回退](../docs/studio-s30.md)

读卡器备份中还留有 S30.1 暂存包和已删除照片的待办记录，回退时请勿整目录覆盖。更新前后的 432 项 DCIM 文件核对一致，留档只含校验清单。Windows 仍报告卷状态警告，建议另存照片。[写卡范围与检查结果](../private/organization/s30b-tests/README.md)

[更新前的 S29.1](../private/backups/before-s29b-20261222-1109/) · [退回 S29.1](../private/rollback/restore-S29a-20261222/) · [使用步骤](../docs/studio-s29b.md)

[S29.1 操作与回退](../docs/studio-s29a.md#回退) · [升级前 S29 完整程序](../private/backups/before-s29a-20261222-0304/) · [S29 程序回退](../private/rollback/restore-S29-20261222/) · [照片核对](../private/organization/s29a-tests/dcim-verified.json)

[更新前 S27](../private/backups/before-s28-20261222-0129/) · [4 项更新回读](../private/backups/before-s28-20261222-0129-verified.json) · [程序和照片复核](../private/organization/s28-tests/README.md#更新后复核) · [DCIM 备份索引](../private/organization/s28-photo-backup.json) · [照片修复与核对](../private/organization/s21-inspect/README.md)

[S27 程序回退包](../private/rollback/restore-S27-20261222/) 请按[回退说明](../docs/studio-s28.md#回退)使用。请勿重新把旧的 S20 追加预览文件放入相机，避免触发佳能目录错误。

## 仿真与开发

[S35 构建](../build/700D.115-s35/) · [S35 回归入口](../firmware/s35/tests/suite.py) · [S34 构建](../build/700D.115-s34/) · [构建与校验](../build/README.md) · [S34 回归入口](../firmware/s34/tests/suite.py) · [S33 构建](../build/700D.115-s33/) · [S33 回归入口](../firmware/s33/tests/suite.py) · [S32 基线](../build/700D.115-s32/) · [原厂编辑对照](../research/s29a/compat/README.md)

[构建输出](../build/700D.115-s28/) · [S28 复测](../firmware/s28/README.md) · [仿真说明](../emulation/README.md) · [快调面板测试](../docs/history/S10.md)

this software is based in part on the work of the Independent JPEG Group
