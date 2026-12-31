# 构建输出与检查样本

源码仓库只包含本页。请先按[构建指南](../docs/BUILD.md)生成本地目录，再打开下方各版本的输出链接。发布清单和复核脚本随仓库提供。

[S39 已安装输出](700D.115-s39/) · [清单](../firmware/s39/release.sha256) · [发布核验](../firmware/s39/tests/verify.py)

[S38.1 输出](700D.115-s38a/) · [发布清单](../firmware/s38a/release.sha256) · [核验](../firmware/s38a/tests/verify.py) · [S38 输出](700D.115-s38/)

[S37.1 输出](700D.115-s37a/) · [清单](../firmware/s37a/release.sha256) · [发布核验](../firmware/s37a/tests/verify.py)

[S37 构建与发布](../docs/studio-s37.md) · [实测](../private/organization/s37-tests/field.html) · [源码](../firmware/s37/README.md) · [研究](../research/s37/README.md) · [S37 输出](700D.115-s37/) · [发布清单](../firmware/s37/release.sha256)

**S36.1**　[输出](700D.115-s36a/) · [发布清单](../firmware/s36a/release.sha256) · [离线验证](../firmware/s36a/tests/verify.py) · [说明](../docs/studio-s36.md)

[S36](700D.115-s36/) 启用新调色程序。[S36.1](../firmware/s36a/README.md)仅改诊断。WSL 构建分别用 bash tools/build.sh s36 和 bash tools/build.sh s36a。增量升级需要按 S35.1 → S36 → S36.1 匹配基线。

**S35.1 基线**　[构建包](700D.115-s35a/) · [87 项清单](../firmware/s35a/release.sha256) · [升级与回归](../firmware/s35a/README.md) · [实机验证](../private/organization/s35a-tests/README.md)

在 WSL 工程根目录运行 bash tools/build.sh s35a，首次发布的独立构建已逐一比对。仅从已经确认的 S35 升级到 S35.1。Windows 的离线核对入口为 [verify.py](../firmware/s35a/tests/verify.py)。

**S35 基线**　[构建包](700D.115-s35/) · [87 项清单](../firmware/s35/release.sha256) · [机身代码](../firmware/s35/README.md) · [操作与验证](../docs/studio-s35.md) · [本机记录](../private/organization/s35-tests/README.md)

在 WSL 工程根目录运行 `bash tools/build.sh s35`。构建后运行 `python3 -B research/s35/cache/check.py --linked --virtual`，核对 [原厂列表与 S35 读数](../research/s35/cache/README.md)。Windows 工程根目录下运行 `python -B -X utf8 firmware/s35/transition.py plan`，在本地核对 S34、S35 清单和升级内容。

**S34**　[构建包](700D.115-s34/) · [87 项清单](../firmware/s34/release.sha256) · [机身代码](../firmware/s34/README.md) · [操作与验证](../docs/studio-s34.md) · [本机记录](../private/organization/s34-tests/README.md)

在 WSL 工程根目录运行 `bash tools/build.sh s34`。构建后用 `python3 -B firmware/s34/heap/test_arm.py --virtual` 检查原厂 ARM 分配器、机内统计代码和临时虚拟机快照。在 Windows 工程根目录运行 `python -B -X utf8 firmware/s34/transition.py plan`，离线核对 S33、S34 清单和差异包，不连接相机。

**S33**　[构建包](700D.115-s33/) · [机身代码](../firmware/s33/README.md) · [操作与验证](../docs/studio-s33.md) · [小堆验证](../firmware/s33/heap/README.md)

在 WSL 工程根目录运行 `bash tools/build.sh s33`。构建后可运行 `python3 -B firmware/s33/heap/test_arm.py` 检查回调复用和计数。Windows 工程根目录下的 `python -B -X utf8 firmware/s33/transition.py plan` 仅比较 S32 和 S33 的升级文件。实机安装前须核对升级包并备份旧版，保留同次构建的程序、模块与符号表。

**S32**　[构建包](700D.115-s32/) · [机身代码](../firmware/s32/README.md) · [操作与验证](../docs/studio-s32.md) · [本机记录](../private/organization/s32-tests/README.md)

在 WSL 工程根目录运行 `bash tools/build.sh s32`。在 Windows 工程根目录用 `python -B -X utf8 firmware/s32/transition.py plan` 离线检查 S31 到 S32 的文件差异和摘要。联机升级前请核对本次完整构建，保留上版备份。启动程序、模块和符号表需来自相同版本。

**S31**　[发布包](700D.115-s31/) · [87 项校验清单](../firmware/s31/release.sha256) · [独立重建清单](../private/organization/s31-tests/repro.sha256) · [整机测试](../firmware/s31/tests/README.md) · [操作与实测](../docs/studio-s31.md)

在 WSL 工程根目录运行 `bash tools/build.sh s31`。两次构建的 87 份文件一致。[75 项离线测试](../private/organization/s31-tests/desktop.log)和 [13 项整机仿真](../firmware/s31/tests/README.md)均通过。

与 S30.2 相比，S31 更新了 `autoexec.bin`、`ML/modules/700D_115.sym`、`ML/FILM/JSTREAM.MO`、`ML/data/zh_cn.bin` 和 `ML/FILM/READ.ME`。程序、模块和符号表需使用同一版。

**S30.2**　[发布包](700D.115-s30b/) · [87 项校验清单](../firmware/s30/recover/release.sha256) · [独立重建清单](../private/organization/s30b-tests/repro.sha256) · [整机仿真与实机回读](../private/organization/s30b-tests/README.md) · [使用及回退](../docs/studio-s30.md)

在 WSL 工程根目录运行 `bash tools/build_link.sh --s30b` 构建 S30.2。与 S30 相比，更新文件限于 `autoexec.bin`、`ML/modules/700D_115.sym`、`ML/data/zh_cn.bin` 和 `ML/FILM/READ.ME`。只选择同一版本的配套文件，保留卡上的照片、设置和其他资源。

当时用读卡器从 [S30](700D.115-s30/) 直接升级至 S30.2。重启后长期 Upload+ 有效，经 USB 核对的 37 项程序文件全部匹配。[S30.1](700D.115-s30a/) 仅暂存并回读，未在实机安装。[S30 清单](../firmware/s30/release.sha256) · [S30.1 清单](../firmware/s30/remote/release.sha256)

S29.2 的[输出](700D.115-s29b/)对应[清单](../firmware/link/release.sha256)。用 [Studio Link](../studio-link/README.md) 选择开发包前先核对同级清单。

[S29.1 构建说明](../firmware/s29a/README.md) · [87 项核对清单](../firmware/s29a/release.sha256) · [所有版本](../docs/versions.md)。历史产物沿用原路径。

这些构建面向 Canon EOS 700D 机身固件 1.1.5。每个版本目录下的 `autoexec.bin` 和 `ML/` 属于同一次构建，核对或回退时应配套使用。构建脚本会写入已有版本目录，重建前先另存需要保留的旧产物。

## S29 文件核对

[87 个文件](../firmware/s29/release.sha256)由 S28 基础包加观察模块、中文标签和随卡说明组成。[构建与验证](../firmware/s29/README.md) · [操作与回退](../docs/studio-s29.md)

## S28 文件核对

[86 项 SHA-256](../firmware/s28/release.sha256) · [复测命令](../firmware/s28/README.md) · [S27 配套回退](../docs/studio-s28.md#回退)

S28 启动文件、JSTREAM.MO、中文包、模块符号与展架需配套。这里是发布目录，不能用空的构建目录覆盖整张卡。

| 位置 | 用途 |
| --- | --- |
| [autoexec.bin](700D.115-s28/autoexec.bin) | 魔灯启动程序 |
| [ML/FILM](700D.115-s28/ML/FILM/) | LUT、取景表 LIVE.BIN、参数、JPEG 模块和许可，配合本版符号表使用 |
| [ML/data](700D.115-s28/ML/data/) | `zh_cn.bin` 中文包、`shelf.dat` 胶卷展架、`dials.dat` 仪表主题 |
| [ML/modules](700D.115-s28/ML/modules/) | 配套模块及 `700D_115.sym` 符号表 |
| [ML/cropmks](700D.115-s28/ML/cropmks/) | 五份原标记及四份 Z 开头的可选构图框 |
| [ML/fonts](700D.115-s28/ML/fonts/) · [ML/COPYING](700D.115-s28/ML/COPYING) | 字体、字体许可和 GPL 许可 |

这里不包含佳能升级程序、个人设置或机身数据。不要把整个 `build/` 复制到卡上。调试构建另存于本机 `private/qemu-only/`，仅供仿真使用。

[上一版 S24](700D.115-s24/) · [S23](700D.115-s23/) · [S22](700D.115-s22/) · [S21](700D.115-s21/) · [S20](700D.115-s20/) · [S19](700D.115-s19/) · [S18](700D.115-s18/) · [S17](700D.115-s17/) · [S16](700D.115-s16/) · [S15a](700D.115-s15a/) · [S15](700D.115-s15/) · [S14](700D.115-s14/) · [S13](700D.115-s13/) · [S12](700D.115-s12/) · [S11](700D.115-s11/) · [S10](700D.115-s10/)

## 其他目录

| 目录 | 内容 |
| --- | --- |
| [700D.115-zh](700D.115-zh/) · [700D.115-studio](700D.115-studio/) | ZH1 与 Studio S2 的原始输出路径 |
| [s3](700D.115-s3/) · [s4](700D.115-s4/) · [s5](700D.115-s5/) · [s6](700D.115-s6/) · [s7](700D.115-s7/) · [s8](700D.115-s8/) · [s9](700D.115-s9/) | 旧版构建，目录名保留 `700D.115-` 前缀 |
| [s10](700D.115-s10/) · [s11](700D.115-s11/) · [s12](700D.115-s12/) · [s13](700D.115-s13/) · [s14](700D.115-s14/) · [s15](700D.115-s15/) · [s15a](700D.115-s15a/) | 快调面板、机内显影和早期查看器 |
| [s16](700D.115-s16/) · [s17](700D.115-s17/) · [s18](700D.115-s18/) · [s19](700D.115-s19/) · [s20](700D.115-s20/) · [s21](700D.115-s21/) · [s22](700D.115-s22/) | 运行时、原生回放、主预览与恢复。S20 的旧版预览布局不建议装回实机 |
| [checks/arm](checks/arm/) | 各版 ARM 字体绘制样本。ZH1 文件名以 `arm-` 开头，S2 以 `studio-arm-` 开头，之后按版本号区分。 |
| [s3-art](s3-art/) · [s4-art](s4-art/) · [s8-art](s8-art/) | 离线绘图样张及工作文件。S8 还在这里读取 DejaVu Sans Bold 字体。 |
| [test](test/) | 早期语言包测试文件 |

开发入口见[构建与测试](../tools/README.md)，实际菜单与仪表画面见[整机仿真](../emulation/README.md)。
