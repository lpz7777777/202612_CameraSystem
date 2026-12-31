# EOS 700D 1.1.5 的自主界面、固件与恢复边界

**建议保留佳能系统，优先把 Studio 做成从 SD 卡启动的完整拍摄界面。** 常用拍摄流程可以进一步统一。脱离 SD 卡独立启动、完全替换佳能系统、在启动损坏后可靠恢复，是三个更高的目标。查到的 700D 公开资料均未提供一套能同时满足这三点的办法。

本页记录公开资料、架构判断和现有备份的只读核验。没有执行机身升级、改写启动标志或向机身闪存写数据，未做整机恢复试验。

## 三种更新分别改变什么

| 路径 | 持久变化 | 能否满足本项目 |
| --- | --- | --- |
| 佳能官方更新 | 安装佳能针对指定机型和版本发布的固件 | 适合官方维护。没有自定义界面、十卷显影插件或整机还原入口的说明 |
| 魔灯与 Studio | 首次安装可设置机身启动标志。启动时从合适的 SD 卡加载程序到内存，与佳能 DryOS 一起运行。部分机身设置可持久保存 | 适合重做仪表、菜单、按键、取景叠加和拍后处理。当前已能启动 Studio 的机身，迭代这些功能无需再次安装魔灯 |
| 自制常驻系统 | 需要改变机身非易失存储中的程序，并解决上电初始化、设备控制、错误处理和独立恢复 | 未发现经验证的 700D 1.1.5 端到端流程，无法以现有转储或官方升级包保证救回 |

佳能的 [EOS 700D 官方 1.1.5 更新说明](https://asia.canon/en/support/0400270302) 指定适用版本为 1.1.4 及以下，已在 1.1.5 无需重刷。正式包内的 `CCF14115.FIR` 为 17,681,104 字节，配有包含简体中文的升级指南。官方说明涉及 EF-S 18–135mm f/3.5–5.6 IS USM 等镜头的像差校正修复。仅凭焦段不能推定具体镜头型号。若另有旧版机身需要官方维护，应核对机型和现版，备份数据，用官方包随附的机型指南完成升级并复查版本。此路径没有说明如何导入自制程序，也未承诺在系统无法启动时恢复。

[魔灯架构说明](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/developer_guide/03_00_architecture.md) 描述了启动标志、可启动存储卡及 `autoexec.bin` 的分工。[700D.115 构建目标](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/platform/700D.115/Makefile) 专门匹配这台机型和版本。日常 Studio 发布只需要配套程序、模块、资源和符号表。`ML-SETUP.FIR`、佳能 `CCF14115.FIR` 和卡根的 `autoexec.bin` 各有用途，不能互换。

官方维护大致经过核对版本、备份照片、准备充满电的电池和单独的维护卡、从机身菜单选择该机型的佳能升级文件、检验版本几个环节。具体见[官方更新包随附的中文操作手册](../vendor/canon-1.1.5/update-procedure-pdf/700d_t5i_x7i-firmwareupdate-zh.pdf)。当前卡上保留了佳能与魔灯两种 FIR，本次均未运行。已有 1.1.5 无需执行这套流程。未找到佳能公开支持的自制 ROM 安装接口。

## 相近项目提供的经验

- [M-Film 的机型表](https://github.com/HNGSeries/mfilm-canon-film-simulation#cameras)有 700D 1.1.5 的单独条目。实际用户在 [700D 测试记录 #19](https://github.com/HNGSeries/mfilm-canon-film-simulation/issues/19) 反馈 0.1.5 模块可运行机内暗房，但菜单会互相覆盖。作者在 0.1.6 调整了切入、退出时对佳能画面的控制。没有证据表明该报告验证了所有后续版本。本项目未安装任何外部相机包。
- [Magic Lantern as a Platform for Digital Photography Research](https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/ei/36/7/ISS-292#page=1) 讨论以原系统和第三方扩展完成摄影研究的路径。对 Studio 来说，是否能稳定拿到按键和可显示的画面、是否能及时交回拍摄控制，和启动代码从哪里读入是不同的工程问题。

## 自主拍摄体验的实际路线

| 使用环节 | 可在现有基础上扩展 | 应保留或通过实机验证 |
| --- | --- | --- |
| 待机与菜单 | 用同一套状态管理仪表、快调、触控和选卷，响应半按立即退出弹窗 | 低电量、过热、写卡、清洁传感器和机身故障等原厂提示必须可见 |
| 实时取景 | 默认让佳能输出连续画面，叠加卷名与控制条。增强调色可按需预览，超时可放弃旧帧 | 确认正常取景、半按对焦、放大、拍照和退出时都不会滞留处理帧。需实测帧间隔与输入延迟 |
| 曝光与对焦 | 用统一控件呈现机身支持的参数，等待机身回报后更新数值 | 保留佳能测光、镜头通信、快门、反光镜和写卡控制，避免未核实的持久属性写入 |
| 胶片 | 保留十卷的后台进阶显影。另可实验把三种常用色调近似成佳能用户风格 | 原生可登记三种用户风格。未发现能原生执行十个 33³ LUT、颗粒和光晕的接口。不能承诺匹配显影结果 |
| 回放 | 继续使用原生浏览、放大和触控，进阶图位于 DCIM 同名 JPG | RAW+JPEG 可能显示 CR2 预览。改变引导方式本身无法改变佳能的文件选择逻辑 |

上述判断基于项目使用的魔灯源码版本 `ed3e7c0df`。[700D 平台特性](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/platform/700D.115/internals.h#L4-L66) 确认 DIGIC V、720 × 480 屏幕、显示缓冲切换和实时滤镜支持，并警告在佳能任务中运行的回调可能拖慢系统、错误的持久属性写入可能影响启动。[模块接口](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/src/module.h#L34-L52) 提供按键及逐帧回调，明确要求避免在垂直同步回调中执行重计算。将同一算法移入机身闪存，无法消除逐帧计算或内存传输成本。

佳能的三个用户风格槽和 EOS Utility 登记能力见 [EOS 700D 说明书第 135 页](https://gdlp01.c-wss.com/gds/0/0300010890/05/EOS_700D_Instruction_Manual_EN.pdf#page=135)。实际效果还受取景模式和机身设置影响。回放的读卡证据与限制见 [Studio S18 实验记录](../firmware/s18/README.md)。

## 备份分别能恢复什么

| 对象 | 可验证的内容 | 不能据此证明 |
| --- | --- | --- |
| 照片、设置、显影备份和完整 Studio 程序 | 在电脑重新读取并核对大小和 SHA-256，可回退同一张可启动卡上的应用 | 普通文件复制不会复制卡的引导标志，也不会恢复机身内的属性 |
| ROM0.BIN、ROM1.BIN | 700D 所属 DIGIC V 在魔灯源码中的默认读取范围各为 16 MiB | 这些是按地址范围导出的数据。即使长度正确，也不能证明覆盖所有芯片、独立控制器和机身个体数据 |
| SFDATA.BIN | 700D 1.1.5 对应的串行闪存读取范围为 8 MiB | 取得此文件不能证明每一段均正确读取，也不能证明校准数据、启动区和所有非易失设置已完整保存 |
| 官方更新包 | 可核对目标版本、文件名和大小 | 未提供把个人转储恢复到机身的功能，不能据此保证系统失去启动能力后可救援 |

大小单位为 MiB，1 MiB 等于 1,048,576 字节。核查依据为 [ROM 读取范围](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/src/rom_values.h#L16-L41)、[转储实现](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/src/debug.c#L108-L160)，以及 [sf_dump 的机型分支](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/modules/dev_tools/sf_dump/sf_dump.c#L87-L93) 和[读写循环](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/modules/dev_tools/sf_dump/sf_dump.c#L31-L48)。该循环没有逐段核实返回值。复制后校验相符只证明副本与来源一致。原始读取质量需要独立来源或再次独立读取才能进一步核实。

### 这台 700D 的核验

本次在电脑上重新读取卡内原有的 ROM0、ROM1、SFDATA 三份导出，依次为 16、16、8 MiB，总计 40 MiB。三份均已复制并回读，SHA-256 与项目中既有转储一致。[三份文件校验清单](../private/organization/s19-tests/rom-manifest.json) · [更新前程序与设置](../private/backups/before-s19-20261221-130452/) · [照片备份索引](../private/organization/s19-photo-backup.json)。卡上的 CCF14115.FIR 与本机留存的官方文件 SHA-256 一致。可用[离线复核脚本](../private/organization/check_s19_snapshot.py)重新比对 351 个备份文件和本机留存的三份转储。

本次没有从相机重新导出机身存储。卡上的旧转储与电脑文件可能来自同一次导出。即使多份文件一致，仍无法证明当前机身全部状态均在备份内，也不构成独立的硬件恢复路径。项目保留的是文件级备份，不包含卡启动扇区的逐扇区镜像。

**备份建议**　保留未改动的转储、原始来源、机型版本、时间与 SHA-256 清单。另留一份在独立介质上，仿真只用工作副本。机身转储可能含有设备标识和个体数据，不公开上传。准备一张已确认可以正常进入佳能界面的普通非启动卡，供排查 SD 卡扩展故障。不要直接删除仍有启动标志的卡上的 `autoexec.bin`，魔灯架构说明提示这可能导致开机停住。

**停止条件**　若普通非启动卡也无法正常启动，程序回退包的帮助有限。涉及启动故障时可先向[佳能中国服务网络](https://www.canon.com.cn/supports/servicenet/)核实该型号是否仍可受理。未证实有一条独立于正常启动、适配相同主板版本并已验证的恢复途径前，不建议在日常使用的机身上尝试常驻改写。

## 仿真能验证到哪一步

[QEMU-EOS 的机型列表](https://github.com/reticulatedpines/qemu-eos/blob/qemu-eos-v4.2.1/magiclantern/run_qemu.py#L76-L84) 包括 700D。[初始化代码](https://github.com/reticulatedpines/qemu-eos/blob/qemu-eos-v4.2.1/hw/eos/eos.c#L1921-L1926) 读取串行闪存文件。[JPEG 硬件模型](https://github.com/reticulatedpines/qemu-eos/blob/qemu-eos-v4.2.1/hw/eos/engine.c#L1090-L1214) 处理部分状态和中断，不能据此确认实际硬件已编解码完整图像。模拟器适合回归菜单、按键、任务状态和虚拟卡读写。真机帧率、光学对焦、传感器时序、写卡断电表现与闪存恢复能力仍需独立证据。
