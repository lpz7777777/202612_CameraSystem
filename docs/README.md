# EOS 700D 使用说明

[首页](../README.md) · [构建与验证](BUILD.md) · [历代版本](versions.md) · [旧版操作笔记](legacy-guide.md)

实机照片、原始日志、旧版发布包与含个人照片的设计稿仅保留在开发机。此目录中的历史文档按当时的工作区记录路径。

[S39 机身说明](studio-s39.md) · [实拍对照](s39-report.html) · [后续计划](studio-next.md)

[S38.1 实机编解码](studio-s38.md) · [实测对照](../private/organization/s38a-tests/field.html) · [后续计划](studio-next.md)

[S37 开发说明](../docs/studio-s37.md) · [实测](../private/organization/s37-tests/field.html) · [源码](../firmware/s37/README.md) · [研究](../research/s37/README.md)

**Studio S36.1**　[使用说明](studio-s36.md) · [实拍报告](../private/organization/s36-tests/field.html) · [开发计划](studio-next.md) · [程序校验](../firmware/s36a/tests/verify.py)

**Studio S35.1 · Canon EOS 700D 1.1.5**　[S35 试拍](studio-s35.md) · [启动控制台](../studio-link/Remote.cmd) · [虚拟相机](../emulation/README.md) · [构建与校验](../build/README.md)

[S35.1](../firmware/s35a/README.md)在一轮编码内部核对原厂 R28 是否切换至下半幅。[实拍报告](../private/organization/s35-tests/field.html) · [验证记录](../private/organization/s35a-tests/README.md)

S35 的 Test+ 专项试拍支持 128 点像素对照和[文件缓存列表计数](../research/s35/cache/README.md)。采样记录含画面信息，按照片资料保管。日常显影保留 S34 的算法。[硬件研究](../research/s35/README.md) · [实拍与验证](../private/organization/s35-tests/README.md)

[S34](studio-s34.md) 继续用 S33 的软件流程显影。电脑端离线研究[彩色 JPEG 编解码](../research/s34/README.md)，机身端分通道观察 DIGIC 5 活动，按拍摄阶段统计[小堆分配](../firmware/README.md#s34-小堆统计)。

[S33 硬件研究](../research/s33/README.md) · [S33 小堆与回调](../firmware/s33/heap/README.md) · [S33 验证记录](../private/organization/s33-tests/README.md) · [CR2 文件读写](../firmware/s32/io/README.md) · [S32 验证记录](../private/organization/s32-tests/README.md)

S31 将长期试拍与文件传输分开授权。使用 Upload+ 后，仍需在机身「调试 → USB 试拍」按 SET 开启 Test+。保存后许可跨重启保留，开机或连接不会自动拍摄。只接入可信主机，用完后再按 SET 关闭并保存。

### S30.2 联机记录

S30 通过读卡器直接升级至 S30.2，S30.1 只暂存过。S30.2 可在重启后通过「调试 → USB 更新」按 SET 复核完整暂存包，并通过 `io` 字段回报暂存故障。安装前仍需在机身核对本次校验码。

[700D 接线实测](../private/organization/s30b-tests/README.md)确认长期 Upload+ 有效，37 项程序文件匹配。电脑可浏览机身离屏绘制的[仪表](../private/organization/s30b-tests/live/01-dash-202410-035604.png)和[胶卷展架](../private/organization/s30b-tests/live/03-right-202411-107045.png)。接线时 `screen=0`、`locked=95`，机身液晶显示和 PLAY 响应尚未确认。佳能 EDSDK 单拍的 3199 使用 Velvia 50，显影用时 55.123 秒，USB 回读的 JPEG 和 CR2 主预览解码后逐像素一致。

[USB 联机与回退](studio-s29b.md) · [桌面开发](../studio-link/README.md) · [S29.2 实拍日志](../private/organization/s29b-field/README.md) · [当前路线](studio-next.md)

[S29.1 使用、实机检查和回退](studio-s29a.md) · [版本目录](versions.md) · [离线查找](../index.html) · [发布验证](../private/organization/s29a-tests/README.md)

[工程首页](../README.md) · [交互预览](../previews/README.md) · [虚拟 700D](../emulation/README.md) · [历代说明](history/README.md)

[S29 实机记录与退出](studio-s29.md) · [硬件研究](../research/s29/README.md) · [分阶段计划](studio-next.md#s29-原厂图像处理研究)

## 按用途查阅

| 想做什么 | 入口 |
| --- | --- |
| 比对像素和原厂文件缓存 | [S35 操作](studio-s35.md) · [机内实现](../firmware/s35/README.md) · [本机记录](../private/organization/s35-tests/README.md) |
| 对照各通道活动和小堆分类 | [S34 操作](studio-s34.md) · [机内实现](../firmware/s34/README.md) · [本机记录](../private/organization/s34-tests/README.md) |
| 追踪拍摄时的内存变化与 JPEG 通道 | [S33 操作](studio-s33.md) · [机内实现](../firmware/s33/README.md) · [只读硬件观察](../firmware/s33/probe/watch.inc) |
| 显影提速、硬件验证与实拍 | [S32 操作](studio-s32.md) · [机内实现](../firmware/s32/README.md) · [本机证据](../private/organization/s32-tests/README.md) |
| 长期单拍授权与实机联调 | [S31 操作和实测](studio-s31.md) · [75 项离线测试](../private/organization/s31-tests/desktop.log) · [13 项整机仿真](../firmware/s31/tests/README.md) |
| 联机开发和重启后复核暂存包 | [S30.2 操作](studio-s30.md) · [读卡器备份](../private/organization/s30b-tests/reader/) · [S30 实机记录](../private/organization/s30-tests/README.md) |
| S29.1 原生回放与编辑限制 | [日常操作](studio-s29a.md) · [观测结果](../research/s29a/README.md) |
| S28 显影加速、分批传输与队列 | [操作和回退](studio-s28.md) · [发布复核](../private/organization/s28-tests/README.md) · [S27 九张实测](../private/organization/s27-field/README.md) |
| S27 内存、显影等待与队列 | [首次开机和回退](studio-s27.md) · [发布复核](../private/organization/s27-tests/README.md) · [S26 八张实测](../private/organization/s26-field/README.md) |
| S26 设置、对齐读取与实测方法 | [操作和回退](studio-s26.md) · [发布复核](../private/organization/s26-tests/README.md) · [S25 实拍基准](../private/organization/s25-field/README.md) |
| 显影顺序、速度与回退 | [S25 操作](studio-s25.md) · [计划](studio-s25-plan.md) · [验证](../private/organization/s25-tests/README.md) · [S24 实拍耗时图](../private/organization/s24-field/speed.html) |
| 显影中心、场景、收藏、极简仪表和构图 | [S24 操作与回退](studio-s24.md) · [画面](../previews/s24/README.md) · [验收](../private/organization/s24-tests/README.md) |
| 显影中切换仪表和展架、看显影记录或恢复任务 | [S23 上机复测](studio-s23.md) · [S23 验证记录](../private/organization/s23-tests/) |
| 换仪表、调参数 | [快捷页切换仪表](../README.md#切换仪表) · [Q 六格与四向键](../previews/s10/index.html) · [光圈叶片](../previews/s9/index.html) |
| 装卷、换卷与实时取景 | [十款配方](film-s3.md#十款配方) · [展架和拨轮](film-s3.md#在-s8-至-s10-切换胶片) · [取景调色三种模式](film-s19.md) |
| 拍后显影与佳能回放 | [RAW+JPEG、进阶预览和备份](film-s21.md) · [关机和删除](film-s21.md#关机和删除) · [异常恢复](film-s21.md#异常恢复) |
| 看速度、日志或实拍成片 | [S28 日志](../tools/s28_log.py) · [S27 日志](../tools/s27_log.py) · [S26 日志](../tools/s26_log.py) · [S25 日志](../tools/s25_log.py) · [S24 日志](../tools/s24_log.py) · [S23 日志工具](../tools/s23_log.py) · [性能监测](film-s15.md#监测页) · [S23 四张 C200 实拍](../private/organization/s23-field/README.md) · [上一组计时图](../private/organization/s21-field/speed.html) |
| 调整照片风格与胶片参数 | [用户风格绑定](film-s10.md) · [离线暗房](../design/film-lab/index.html) · [十款 LUT](../design/film-lab/Studio-700D-LUTs.zip) |
| 初装、维护与回退 | [首次安装和停用](EOS-700D-Magic-Lantern.md) · [电脑备份与回退包](../private/README.md) · [机身备份的恢复范围](research-700d-rom-s19.md) |
| 查看或分享设计 | [作品图库](../previews/s8/posters.html) · [分享包](../design/Studio-700D/README.md) · [摄影署名和许可](../design/Studio-700D/Studio-700D-all/Credits.txt) · [概念稿](../design/README.md) |

## 开发与验证

- **S35**　[增量构建](../firmware/s35/apply.py) · [缓存测试](../research/s35/cache/check.py) · [像素比对](../research/s35/pixels/compare.py) · [整机测试](../firmware/s35/tests/suite.py)
- **S34**　[增量构建](../firmware/s34/apply.py) · [小堆分类测试](../firmware/s34/heap/test_arm.py) · [通道观察](../firmware/s34/probe/watch.inc) · [整机测试](../firmware/s34/tests/suite.py)
- **S33**　[增量构建](../firmware/s33/apply.py) · [小堆测试](../firmware/s33/heap/test_arm.py) · [拍摄阶段记录](../firmware/s33/probe/heap.inc) · [整机测试](../firmware/s33/tests/suite.py)
- **S32**　[增量构建](../firmware/s32/apply.py) · [读写](../firmware/s32/io/README.md) · [硬件观察](../firmware/s32/probe/watch.inc) · [整机测试](../firmware/s32/tests/suite.py)
- **S31**　[机身程序](../firmware/s31/README.md) · [测试说明](../firmware/s31/tests/README.md) · [发布清单](../firmware/s31/release.sha256) · [构建与校验](../build/README.md)
- **S30.2**　[机身开发](../firmware/s30/README.md) · [复核逻辑](../firmware/s30/recover/apply.py) · [构建脚本](../tools/build_link.sh) · [校验清单](../firmware/s30/recover/release.sha256) · [仿真](../emulation/README.md)
- **S28**　[S28 开发与复测](../firmware/s28/README.md) · [构建脚本](../tools/build_s28.sh) · [运行代码](../firmware/s28/src/) · [回归](../private/organization/s28_field.py)
- **S27**　[S27 开发与复测](../firmware/s27/README.md) · [构建脚本](../tools/build_s27.sh) · [运行代码](../firmware/s27/src/) · [回归](../private/organization/s27_field.py)
- **S26**　[S26 开发与复测](../firmware/s26/README.md) · [构建脚本](../tools/build_s26.sh) · [运行代码](../firmware/s26/src/) · [回归](../private/organization/s26_field.py)
- **S25**　[S25 开发与复测](../firmware/s25/README.md) · [构建脚本](../tools/build_s25.sh) · [运行代码](../firmware/s25/src/) · [实拍文件回归程序](../private/organization/s25_real.py)。
- **构建与仿真**　[源码结构](../firmware/README.md) · [构建工具](../tools/README.md) · [各版输出](../build/README.md) · [脚本示例](../scripts/README.md) · [仿真输出索引](../private/emulation/README.md)。
- **技术依据**　[系统规划](studio-next.md) · [S22 重构与实机验收](studio-s22.md) · [原生回放如何读取 CR2](research-cr2-s19.md) · [实拍、故障与备份核验](../private/organization/README.md)。

## 历史版本

[版本索引](history/README.md)汇集 ZH1 至 S26 的说明、代码与测试，包含[三款仪表](history/S8.md)、[快调面板](history/S10.md)、[早期自动显影](history/S11.md)和[恢复原生 PLAY](film-s18.md)等阶段。复测旧版时请使用[对应的仿真入口](../emulation/versions/README.md)。S20 的追加预览布局存在启动风险，旧片检查与恢复请参阅 [S21 修复记录](../private/organization/s21-inspect/README.md)。
