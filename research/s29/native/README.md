# EOS 700D 1.1.5 原厂 JPEG 路径研究

[静态核验](flow.py) · [原厂与 S28 回放](play.py) · [QEMU 覆盖插件](cover.c) · [机内编辑试验](editor.py) · [汇总复核](verify.py) · [本地证据](../../../private/organization/s29-tests/native/)

## 从真实回放入手

在这台 700D 的 1.1.5 转储上，找到两组不同的彩色 JPEG 请求。回放侧和显影侧分别有独立的通道初始化表。两组的编码都把输入接到 3、输出接到 5。解码反过来。**四张资源表里有 17 个相同的资源标识。** 这给出了两个应观察的入口，但无法据此安排两个硬件作业并行。

本次可以在虚拟机里跟到佳能代码提交 JPEG 输入。机身的输出像素、独立编码能力、处理速度以及连拍中抢占恢复都尚待验证。研究脚本只读已有转储与本地文件。插件仅在宿主程序中记录指定指令是否经过，未对机身发出调用，未修改 ROM 或已安装的模拟器。

### 交叉核验

[flow.py](flow.py) 先对比 [S19 转储清单](../../../private/organization/s19-tests/rom-manifest.json) 和当前 ROM1 的 SHA-256，再用 [S28 机型符号表](../../../build/700D.115-s28/ML/modules/700D_115.sym) 核对 ARM 分支目标。脚本复算 24 个 PC 相对诊断字符串引用，检查通道来源、相同状态对象、连接立即数、回调、资源创建与释放调用点。记录见 [flow.log](../../../private/organization/s29-tests/native/flow.log)。这些检查对当前固件有效，不能套到其他机型或版本。函数名有些是按诊断信息赋予的描述，没有恢复原厂声明。

| 操作 | 候选任务 | 读入路径 | 写出路径 | 证据范围 |
| --- | --- | --- | --- | --- |
| 普通回放，准备输入 | ImgPlayDr | R25 → 5 | 3 → W18 | 模拟器观察到输入。写端在后续 Update 阶段，只有静态证据 |
| 分批读入 | DecJpgPs DivRead | R25 → 5 | 未识别新的输出协议 | 入口引用同一状态，调用时机与完整流程未确认 |
| 回放侧编码 | ImgPlayDr / EncJpgPs | R25 → 3 | 5 → W18 | 诊断引用、参数表、直接调用、回调与资源表 |
| 显影侧解码 | Develop | R13 → 5 | 3 → W20 | 通道来源、连接调用与资源表 |
| 显影侧编码 | sasEncodeJpeg / DevelopPath | R13 → 3 | 5 → W20 | 包括 DCF 再编码的两处请求与等待 |
| 普通搬运 | ImgPlayDr | R25 → 6 | 6 → W18 | 有照片的六次 PLAY 均出现于解码请求前 |

R 和 W 是从内存读、往内存写的 EDMAC 通道号，全部使用十进制。3、5、6 是连接编号。两者不能混用。R25 对应读通道索引 7，R13 对应 5。W18 对应写索引 9，W20 对应 11。佳能的配置镜像可同时留有多条旧映射。解码与编码的区分需要关联通道活动、连接变化、几何和操作顺序。若只记录到一侧，应保留为单端证据。若只命中连接 6 或静态镜像，不能证明发生编解码。

### 两组资源是否可以并行

初始化函数将两路通道传给编解码各自的设置对象，同步创建资源申请表。四表末四项和按 [ML 的通道表](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/src/edmac.c) 计算的两个通道、两个连接逐项一致。下表对角线是表内不同标识数量，其他位置是共同标识数量。

| 请求 | 回放解码 | 回放编码 | 显影解码 | 显影编码 |
| --- | ---: | ---: | ---: | ---: |
| 回放解码 | 33 | 23 | 23 | 27 |
| 回放编码 | 23 | 25 | 17 | 23 |
| 显影解码 | 23 | 17 | 29 | 23 |
| 显影编码 | 27 | 23 | 23 | 31 |

不能从标识相同直接推断每个资源是否独占，但按独立作业设计并发有争用风险。S33 应先排单个硬件作业和 ARM 调色的错峰处理，避免两路同时申请或互等。

### 编码路径有哪些差异

- **回放驱动。** Direct Print 中 Dp_YuvToJpeg 引用 Dp_ExecuteJpegEncoding。下游的消息编号 7 与 ImagePlayDriver 分派表的 StartEncodeJpeg 对应。打印侧另有编号 1 的解码请求。这是跨消息队列的静态关联，未在实机打印流程追踪。没有必要为此连接打印机或发起打印。优先观察回放驱动的复用机会。
- **回放编码条件。** 可见 Qscal 相关字段限制，校验分支接受 2～98 的偶数值，另有输出超限后的再次尝试和 JPEG 超时、芯片错误处理。没有证据说明可以传入任意 DQT、DHT 或保证各条始终使用相同量化表。是否支持 5184 × 16、32、64 需要单独验证。校验中出现宽高上界不足以证明这些尺寸被接受。
- **回放资源生命周期。** 两路各有 Complete、Abort、Pop 回调注册和解除，存在锁资源、启动写端与读端、等待结果、停止、释放的调用。回放驱动中请求和释放分别从不同分支进入。任意超时后延迟到达的回调和缓冲区归属都要先处理清楚。
- **机内编辑与显影。** sasEncodeJpeg 及其 DCF 分支引用同一组 Develop 编码请求、信号量等待和收尾。该路径有自己的缓冲管理、注册和内存分配，不应假定与回放驱动参数等价。是否每个菜单条目和图片格式都经此路径仍需实机区分。
- **分段解码。** 普通 DecJpgPs 请求和 DivRead 共用读通道与连接。可分段读入压缩码流仍不能证明能分段取出像素。UpdateParameterDecodeJpeg 附近配置写通道，ResumeDecodeJpeg 附近启动写端，不能从这两个名字推导出任意行间暂停能力。
- **重复的诊断名称。** 两处 RequestEncodeJpeg 分属不同路径。JpCoreDecodeBaselineComplete 和 JpCoreEncodeComplete 位于 EekoJpCore.c 相关字串区，S28 无此导出。不能把名字当成可调用接口。[silent 的无损实现](https://github.com/reticulatedpines/magiclantern_simplified/blob/ed3e7c0df/modules/silent/lossless.c)可帮助理解锁和通道资源的编码规则，其 RAW 格式与彩色 SOF0 不同。

## QEMU EOS 真机代码对照

本地 QEMU EOS 的源码提交为 [4b667a1d](https://github.com/reticulatedpines/qemu-eos/blob/4b667a1d3c08ab7a55835d15ddbd884fa754946d/hw/eos/engine.c#L1163-L1291)。原有的程序未更改。临时虚拟机使用这台 700D 的 ROM1 和 SFDATA 副本。四个条件均独立冷启动，分别使用纯佳能启动与 S28 启动，均只按一次 PLAY。每次比较启动后的空闲窗口、按键后约 3 秒的访问、命中代码位置和 SDIO 覆盖，对照原件复核虚拟卡内输入文件未变。[核验结果](../../../private/organization/s29-tests/native/verify.log)

| 条件 | 佳能读取的图像数据 | 输入阶段 R25 日志 | 独立记录 |
| --- | ---: | --- | --- |
| 空 DCIM | 0 | 无图像请求 | [纯佳能](../../../private/organization/s29-tests/native/stock-empty.json) · [S28](../../../private/organization/s29-tests/native/s28-empty.json) |
| 3172 基础 JPG | 7,758,436 B | 1896 × 4096 | [纯佳能](../../../private/organization/s29-tests/native/stock-base.json) · [S28](../../../private/organization/s29-tests/native/s28-base.json) |
| 3172 进阶 JPG | 8,366,487 B | 2044 × 4096 | [纯佳能](../../../private/organization/s29-tests/native/stock-jpeg.json) · [S28](../../../private/organization/s29-tests/native/s28-jpeg.json) |
| 3172 进阶 JPG + CR2 | 8,338,507 B，来自 CR2 主预览 | 2036 × 4096 | [纯佳能](../../../private/organization/s29-tests/native/stock-pair.json) · [S28](../../../private/organization/s29-tests/native/s28-pair.json) |

图像列是文件或 IFD0 主预览范围内去重的 SDIO 覆盖。配对模式还读了 CR2 元数据，但没有读同名 JPEG。EDMAC 列为模型给出的传输几何，包含对齐或填充，不代表图像的高宽或实际消耗的文件字节数。

六个有图场景都进入驱动的普通解码入口，先经连接 6 进行通道搬运，再经过请求、等待、JP51 配置、切到读连接 5 及分包输入。没有进入 DivRead 分支。仅依据分包输入无法推断按行解码能力。每次冷启动都初始化编码与解码，即便选择空卡也会初始化。纯佳能空卡在 PLAY 后也有 ShootBlac 的 JP51 配置访问。因此捕捉到初始化或单个 JP51 访问无法直接断定有照片处理。

### 实际进入佳能原生菜单的两次试验

在两张单独虚拟卡上只放 3172 进阶 JPG，纯佳能启动后打开 MENU，进入回放第 1 页。分别选中[调整尺寸](../../../private/organization/s29-tests/native/resize-07-down.png)和[创意滤镜](../../../private/organization/s29-tests/native/filters-06-left.png)，按 SET 等 4 秒，再按两次 SET，各等 2 秒。

- [调整尺寸轨迹](../../../private/organization/s29-tests/native/stock-resize.json)及[末帧](../../../private/organization/s29-tests/native/resize-10-spc.png)
- [创意滤镜轨迹](../../../private/organization/s29-tests/native/stock-filters.json)及[末帧](../../../private/organization/s29-tests/native/filters-09-spc.png)

两次都读全 8,366,487 B，均止于相同的 JPEG 输入阶段。每次按键后截图与选中菜单项时一致。约 8 秒的观察内没有进入 Update、Resume、写端输出、重新编码或保存选择。原件经比对保持完整。**只能确认选中了原厂菜单并进入读图代码，不能宣称已跑通编辑或编码。**

模拟器在 [EDMAC 实现](https://github.com/reticulatedpines/qemu-eos/blob/4b667a1d3c08ab7a55835d15ddbd884fa754946d/hw/eos/engine.c#L418-L582)中能搬入压缩数据，对 6/7 有直通处理，未知写连接可返回占位数据。[JP51 处理](https://github.com/reticulatedpines/qemu-eos/blob/4b667a1d3c08ab7a55835d15ddbd884fa754946d/hw/eos/engine.c#L1163-L1291)仅模拟部分状态与中断，未实现该 JPEG 像素流。轨迹中的 control 为 0x80000000，未设置该模型用来触发 Start 的最低位。无法证明固件等待的是哪一项物理事件，未人为补中断或伪造完成标志。模型的 CHSW 直接读与佳能 RAM 镜像读取也不同。这里以宿主记录的配置写入加独立代码覆盖为准，不依靠猜测返回值。

## 机身取证和 S30 的优先顺序

1. 保持 S28 成片算法工作，机身仅观察。待队列清空，先记录待机和 PLAY 作为背景，再使用[佳能调整尺寸](https://asia.canon/en/support/8201775900)将支持的 JPEG L/M/S1/S2 另存为较小 JPEG。RAW 和 S3 不适用。尽量选能识别的独立 JPEG。照片与原件核对后取得不同选项的基准记录。
2. 在新的独立 JPG 上使用[拍后创意滤镜](https://asia.canon/en/support/8201774400)并保存副本。原厂对 RAW+L 配对应用滤镜时使用 RAW 源，另存 JPEG。把这种情况单列为对照。仅进入菜单和确认保存的行为应分开标记，避免将准备预览误算为编码。
3. 先评估两路各自能否稳定看到编码方向及真实 JPEG 落盘。R25/W18 有异步驱动组织、回调和容量限制，优先评估能否在正确上下文中复用。R13/W20 与原厂显影及分配关系更紧，若实机只有该对命中，先厘清任务所有权并补试，不直接调用。若只有旧映射或短活动漏采，保留不确定结论。
4. 启动独立编码试验前，应有锁的成功和失败判据、输入与输出缓冲寿命、缓存同步、完成和取消的独立通知、超时回收、迟到回调处理。仅有锁与连接编号仍缺少这些条件。若无法在安全点取消，不能抢占佳能拍摄或复用缓冲。默认显影不应切换。
5. 首次编码即使用隔离测试数据，先测固定尺寸色条、色度顺序、步幅、颜色范围、饱和、量化、输出容量以及元数据，量出每次请求固定开销。再测 5184 像素宽的多种高度和每条 DQT、DHT、采样、DC 重置与对齐。若输出超限引起量化变化，整图不能直接用同一组表拼接。硬件结果需重新用独立 JPEG、CR2 主预览、重启索引与原生 PLAY 试验。
6. 解码单独验证跨输入缓冲的状态保持、暂停和按需出行。把需要 34.17 MiB 整帧 YUV 的接口和能受限输出的接口分开评估。S33 双缓冲应计入搬移、缓存维护和内存竞争，比较从拍照到成片的净收益。

## 复现

在 WSL Ubuntu 工程根目录操作。需原有 700D 本地转储、S28 发布包、S28 实拍归档、S19 摘要、QEMU EOS 含插件支持、编译插件的 GCC 与已有仿真依赖。机身级仿真使用临时文件夹内的 sd.img / cf.img，结束后释放。复测将刷新下列本机研究结果，绝不访问物理卡。打开编译优化不影响宿主插件，Python 断言应保留。

~~~bash
source ~/ml700d-work/env.sh
d=research/s29/native
python3 -B "$d/flow.py"
for b in stock s28; do
    for c in empty base jpeg pair; do
        python3 -Bu "$d/play.py" "$c" "$b"
    done
done
python3 -Bu "$d/editor.py" resize
python3 -Bu "$d/editor.py" filters
python3 -B "$d/verify.py"
~~~

[宿主插件](cover.c)只输出固定标识，限制重复命中数。动态标签只证明到达某条指令，不能证明调用已成功返回。原始模拟器日志只在临时文件中保留，归档为筛选后的事件列表、区域读数及测试菜单截图。以上比较不将 QEMU 耗时换算为实机性能。
