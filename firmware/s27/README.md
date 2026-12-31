# Studio S27 · 内存保护与显影内核

[机身操作](../../docs/studio-s27.md) · [实机基准](../../private/organization/s26-field/README.md) · [发布核验](../../private/organization/s27-tests/README.md) · [86 项清单](release.sha256) · [发布包](../../build/700D.115-s27/)

## 核心实现

| 范围 | 实现与证据 |
| --- | --- |
| JPEG 与调色 | [定点 JPEG](accel/README.md) · [调色、颗粒、光晕](color/README.md) · [硬件接口验证](io/hardware.md) |
| 分配 | [工作区策略](memory/README.md) · [申请与释放](src/lab/arena.inc) · [双段 IJG](memory/split.py) |
| 传输 | [CR2 流式组装和校验](io/README.md) · [校验循环](src/lab/byte_sum.inc) · [ARM 差分](test_sum.py) |
| 显影 | [中心与操作](src/lab/README.md) · [工作线程](src/lab/lab.inc) · [双张状态机](src/lab/burst.inc) · [调度边界测试](test_burst.py) |
| 文件安全 | [记录和恢复](src/storage/README.md) · [故障仿真](../../private/organization/s27-tests/README.md#中断恢复) · [主机存储回归](test_storage.py) |
| 系统 | [运行时](src/runtime/) · [软件延迟](src/runtime/latency.inc) · [日志生成](src/runtime/rt_log.inc) · [日志解析](../../tools/s27_log.py) |
| 界面 | [仪表与 Q](display/README.md) · [控制](src/controls/) · [菜单](src/menu/studio_tools.inc) · [中文](io-labels.txt) · [取景](LIVE.md) |

**内存与队列。** [启动常驻表](ram/README.md)在普通内存分配，最终版本给小堆增加 16,384 字节可用量。保留严格安全线。[LUT 装载](src/lab/lut.inc)整块不足时分 3～11 页。[队首等待](src/lab/pressure.inc)在 JPEG 未提交时保留当前任务、释放临时缓冲、延时评估资源并复核源文件。记录 alloc、重试次数和等待时间。S26 的三条旧任务在普通启动与故障注入运行中均已验证。

**同图差分。** 3158～3165 采用 Kodak Gold 200。前五张以 S26 实机 JPEG 为基准，后三张对照 S26 离线补显影。八份完整 JPEG 含 EXIF 与缩略图逐字节相同。JPEG 加胶片处理从 35,704,389,474 降至 34,488,719,214 个 ARM 指令槽，减少 3.40%。扣除调色后的部分减少 5.37%。计数不含文件系统、CR2、排队和等待。

**CR2。** 生成阶段对齐来源扇区，8 张 64 KiB 档非对齐来源读取从 3,763 降到 55，增加约 244.63 MB 搬移。候选仍与预期内容逐字节核对。关闭「CR2 对齐读取」可以单独对比这项变化。未启用未验证的硬件编解码接口。

**工作区。** 5184 × 3456 调色工作区 1,047,568 字节，八张实拍的 JPEG 连续工作区最高 237,632 字节。优先 256 KiB，再试两块 128 KiB。CR2 只用原两页缓冲，最大每页 64 KiB。连续内存和拍摄池压力仍需实机观察。

**升级。** S27 可接续通过校验的 S21～S26 记录，保留原记录的引擎编号和回执格式。旧版不识别 S27 新任务。待队列清空并核对完异常记录再降级。启动程序、JSTREAM.MO、语言包、700D_115.sym 及随卡说明成套使用，十卷配方未变。

## 构建与验证

在 WSL Ubuntu 的工程根目录执行。需本机 ARM 工具链、Python 与已归档的基础源码。整机流程还需要本机 ROM、SFDATA、前代构建和受控的照片副本。脚本以虚拟卡工作。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s27
bash firmware/s27/verify.sh
bash firmware/s27/verify.sh --camera
python3 -B private/organization/s23_queue_test.py
~~~

[构建脚本](../../tools/build_s27.sh)核对上游归档，解压到隔离目录，[补丁](700D.115.patch)和[integrate.py](integrate.py)装入各模块，[常驻表集成](ram/apply.py)检查启动顺序。单独编译 JPEG 和调色，再用 [seal.py](seal.py)比对模块的长度、SHA-256 与机内校验常量。固定版本记录在 [lab_codec.h](src/lab/lab_codec.h)。改变编译器或成像代码时应重新做同图差分、恢复兼容性评审与发布清单核对。构建不会自动改动引擎标识或实卡。

[verify.sh](verify.sh)先按发布清单验证主机、ARM 与内存文件测试。带 `--camera` 时继续机身按键、取景、显影、同图三轮和恢复。正式版照常从本机归档装载，拍摄输入、强制中断、内存和错误注入均在临时副本中执行。测试分段结果与偏差见[发布核验](../../private/organization/s27-tests/README.md)。
