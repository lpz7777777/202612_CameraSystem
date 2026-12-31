# Studio 版本记录

[当前操作指南](../README.md) · [旧版仿真入口](../../emulation/versions/README.md) · [本机测试与备份](../../private/organization/README.md)

按版本查当时的机身操作、源码和回归记录。历史说明保留原有按键、成片路径、回退步骤和限制。实际拍摄以卡上版本为准。早期自制查看器已在 S18 改为佳能原生 PLAY。

## 中文菜单、胶片与仪表

| 版本 | 主要变化 | 相关资料 |
| --- | --- | --- |
| [ZH1](ZH1.md) | 中英文切换、字库和菜单翻译 | [初装与停用](../EOS-700D-Magic-Lantern.md) |
| [S2](S2.md) | 首版 Studio 仪表与快捷菜单 | [八款早期配方](../film.md) |
| [S3](S3.md) | 扩展为十款胶片，加入拍照取景选片 | [配方与恢复](../film-s3.md) |
| [S4](S4.md) | 胶卷展架、分类与色带列表 | [展架资源](../../firmware/s4/) |
| [S5](S5.md) | 展架嵌入菜单，主拨轮换卷 | [实现](../../firmware/s5/) |
| [S6](S6.md) | 长按 SET、回放键预览、触控与仪表刷新 | [取景预览](../../previews/s6/index.html) |
| [S7](S7.md) | 快捷页与胶片栏目的过渡 | [实现](../../firmware/s7/) |
| [S8](S8.md) | A 曜黑光圈、C 柯达暗房、E 冰蓝航迹 | [三款仪表预览](../../previews/s8/index.html) |
| [S9](S9.md) | 逐档光圈、局部重绘与快捷切换仪表 | [叶片预览](../../previews/s9/index.html) · [实现](../../firmware/s9/README.md) |
| [S10](S10.md) | Q 六格、四向面板与用户风格绑定 | [调色说明](../film-s10.md) · [交互预览](../../previews/s10/index.html) · [实现](../../firmware/s10/README.md) |

## 机内显影与回放

| 版本 | 机身操作 | 实现与测试 |
| --- | --- | --- |
| [S11](S11.md) | [自动显影、主图与原片恢复](../film-s11.md) | [机内显影验证](../../firmware/s11/README.md) |
| [S12](S12.md) | [连拍排队与成片回放](../film-s12.md) | [进度恢复与文件保护](../../firmware/s12/README.md) |
| [S13](S13.md) | [低内存与错误码](../film-s13.md) | [内存压力测试](../../firmware/s13/README.md) |
| [S14](S14.md) | [快速回看、翻片与缓存](../film-s14.md) | [查看器测试](../../firmware/s14/README.md) |
| S15 / S15a | [PLAY 回放与系统监测](../film-s15.md) | [底层优化](../../firmware/s15/README.md) · [闪退修复](../../firmware/s15a/README.md) |
| S16 | [取景、预载与九宫格](../film-s16.md) | [运行时与硬件核查](../../firmware/s16/README.md) |
| S17 | [主图放大与净屏](../film-s17.md) | [算法与仿真](../../firmware/s17/README.md) |
| S18 | [恢复原生 PLAY，保留 RAW+JPEG](../film-s18.md) | [原生回放读卡核对](../../firmware/s18/README.md) |
| S19 | [取景调色的三种模式](../film-s19.md) | [取景验证](../../firmware/s19/README.md) · [CR2 预览研究](../research-cr2-s19.md) |

## CR2 预览、任务恢复与底层重构

**S20 旧布局有启动风险。** 如需处理当时的照片，先查看 [S21 兼容修复记录](../../private/organization/s21-inspect/README.md)。请保留原始 CR2，避免将采用旧追加布局的文件重新放回机身。

| 版本 | 使用与恢复 | 实现与测试 |
| --- | --- | --- |
| S20 | [历史追加预览与日志](../film-s20.md) | [实现](../../firmware/s20/README.md) · [实拍核查](../../private/organization/s20-inspect/README.md) |
| S21 | [兼容预览、关机及删片](../film-s21.md) | [任务恢复](../../firmware/s21/README.md) · [实拍 3133～3136](../../private/organization/s21-field/README.md) |
| S22 | [运行时重构与上机验收](../studio-s22.md) | [调度与显示](../../firmware/s22/README.md) · [实拍 3137～3140](../../private/organization/s22-field/README.md) |
| S24 | [显影中心、场景与取景](../studio-s24.md) | [开发与复测](../../firmware/s24/README.md) · [本机验证](../../private/organization/s24-tests/README.md) |
| S28 | [分批传输与显影节拍](../studio-s28.md) | [源码](../../firmware/s28/README.md) · [验证](../../private/organization/s28-tests/README.md) |
| S27 | [内存保护、显影恢复与 JPEG 提速](../studio-s27.md) | [源码](../../firmware/s27/README.md) · [验证](../../private/organization/s27-tests/README.md) |
| S26 | [JPEG、胶片、CR2 和内存](../studio-s26.md) | [源码](../../firmware/s26/README.md) · [验证](../../private/organization/s26-tests/README.md) · [S25 八张实机](../../private/organization/s25-field/README.md) |
| S25 | [全尺寸显影优化与连拍调度](../studio-s25.md) | [源码](../../firmware/s25/README.md) · [验证](../../private/organization/s25-tests/README.md) · [S24 五张实机](../../private/organization/s24-field/README.md) |
| S23 | [显影中切换仪表和展架](../studio-s23.md) | [开发与复测](../../firmware/s23/README.md) · [本机验证](../../private/organization/s23-tests/) |
