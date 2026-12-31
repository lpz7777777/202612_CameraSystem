# Studio S26 · 全尺寸显影内核

[机身操作](../../docs/studio-s26.md) · [实机基准](../../private/organization/s25-field/README.md) · [发布核验](../../private/organization/s26-tests/README.md) · [86 项清单](release.sha256) · [发布包](../../build/700D.115-s26/)

## 核心实现

| 范围 | 实现与证据 |
| --- | --- |
| JPEG 与调色 | [定点 JPEG](accel/README.md) · [调色、颗粒、光晕](color/README.md) · [硬件接口验证](io/hardware.md) |
| 分配 | [工作区策略](memory/README.md) · [申请与释放](src/lab/arena.inc) · [双段 IJG](memory/split.py) |
| 传输 | [CR2 流式组装和校验](io/README.md) · [校验循环](src/lab/byte_sum.inc) · [ARM 差分](test_sum.py) |
| 显影 | [中心与操作](src/lab/README.md) · [工作线程](src/lab/lab.inc) · [双张状态机](src/lab/burst.inc) · [调度边界测试](test_burst.py) |
| 文件安全 | [记录和恢复](src/storage/README.md) · [故障仿真](../../private/organization/s26-tests/README.md#中断恢复) · [主机存储回归](test_storage.py) |
| 系统 | [运行时](src/runtime/) · [软件延迟](src/runtime/latency.inc) · [日志生成](src/runtime/rt_log.inc) · [日志解析](../../tools/s26_log.py) |
| 界面 | [仪表与 Q](display/README.md) · [控制](src/controls/) · [菜单](src/menu/studio_tools.inc) · [中文](io-labels.txt) · [取景](LIVE.md) |

**同图差分。** S25 机内的 3150～3157，前两张 800T、后六张 Gold 200。S25 与 S26 正式 ARM 模块输出的整份 JPEG（含缩略图、EXIF）均和机内逐字节相同。JPEG 加胶片处理从 37,517,708,518 降至 35,916,525,856 个 ARM 指令槽，减少 4.27%。调色减少 4.80%，其余部分减少 3.93%，分母不同。计数不含文件系统、CR2、排队和等待。

**CR2。** 生成阶段对齐来源扇区，8 张 64 KiB 档非对齐来源读取从 3,763 降到 55，增加约 244.63 MB 搬移。候选仍与预期内容逐字节核对。关闭「CR2 对齐读取」可以单独对比这项变化。未启用未验证的硬件编解码接口。

**内存。** 5184 × 3456 调色工作区 1,047,568 字节，八张实拍的 JPEG 连续工作区最高 243,600 字节。优先 256 KiB，再试两块 128 KiB。CR2 只用原两页缓冲，最大每页 64 KiB。连续内存和拍摄池压力仍需实机观察。

**升级。** S26 可接续通过校验的 S21～S25 记录，保留原记录的引擎编号和回执格式。旧版不识别 S26 新任务。待队列清空并核对完异常记录再降级。启动程序、JSTREAM.MO、语言包、700D_115.sym 及随卡说明成套使用，十卷配方未变。

## 构建与验证

在 WSL Ubuntu 的工程根目录执行。需本机 ARM 工具链、Python 与已归档的基础源码。整机流程还需要本机 ROM、SFDATA、前代构建和受控的照片副本。脚本以虚拟卡工作。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s26
bash firmware/s26/verify.sh
bash firmware/s26/verify.sh --camera
python3 -B private/organization/s23_queue_test.py
~~~

[构建脚本](../../tools/build_s26.sh)核对上游归档，解压到隔离目录，[补丁](700D.115.patch)和[integrate.py](integrate.py)装入七个源码目录。单独编译 JPEG 和调色，再用 [seal.py](seal.py)比对模块的长度、SHA-256 与机内校验常量。固定版本记录在 [lab_codec.h](src/lab/lab_codec.h)。改变编译器或成像代码时应重新做同图差分、恢复兼容性评审与发布清单核对。构建不会自动改动引擎标识或实卡。

[verify.sh](verify.sh)先按发布清单验证主机、ARM 与内存文件测试。带 `--camera` 时继续机身按键、取景、显影、同图三轮和恢复。正式版照常从本机归档装载，拍摄输入、强制中断、内存和错误注入均在临时副本中执行。测试分段结果与偏差见[发布核验](../../private/organization/s26-tests/README.md)。
