# Studio S25 · 全尺寸显影内核

[机身操作](../../docs/studio-s25.md) · [实机基准](../../private/organization/s24-field/README.md) · [发布核验](../../private/organization/s25-tests/README.md) · [86 项清单](release.sha256) · [发布包](../../build/700D.115-s25/)

## 核心实现

| 范围 | 实现与证据 |
| --- | --- |
| JPEG 与调色 | [定点 JPEG](accel/README.md) · [调色、颗粒、光晕](color/README.md) · [硬件接口验证](io/hardware.md) |
| 传输 | [CR2 流式组装和校验](io/README.md) · [校验循环](src/lab/byte_sum.inc) · [ARM 差分](test_sum.py) |
| 显影 | [中心与操作](src/lab/README.md) · [工作线程](src/lab/lab.inc) · [双张状态机](src/lab/burst.inc) · [调度边界测试](test_burst.py) |
| 文件安全 | [记录和恢复](src/storage/README.md) · [故障仿真](../../private/organization/s25-tests/real-validation.md) · [主机存储回归](test_storage.py) |
| 系统 | [运行时](src/runtime/) · [软件延迟](src/runtime/latency.inc) · [日志生成](src/runtime/rt_log.inc) · [日志解析](../../tools/s25_log.py) |
| 界面 | [仪表与 Q](display/README.md) · [控制](src/controls/) · [菜单](src/menu/studio_tools.inc) · [中文](io-labels.txt) · [取景](LIVE.md) |

S24 的 3145～3149 五张实拍分别经过两版正式 ARM 引擎，完整 JPEG 均与机内输出一致。主图、缩略图、EXIF、采样、颗粒与光晕均纳入。编解码及胶片合计约少 8.78% 的 ARM 指令槽。单独替换调色时调色区减少 12.98%，两个比例的分母不同，不能相加。64 KiB 同值比较和 FNV 计算分别减少约 54.45% 和 60.17% 的函数内指令。读写切换次数和非对齐来源读取减少，候选读取略增。影响真实吞吐的设备等待、CPU 周期与缓存需要实测。

**内存。** 5184 × 3456 调色工作区 1,047,568 字节，JPEG 234,016 字节。CR2 使用两页缓冲，最大每页 64 KiB。整机代码与状态也占内存，发布版调试记录空页测试小堆峰值余量 21,080 字节，比 S24 少 3,072。持续拍摄、同时开启额外模块及不同镜头的内存余量尚待真机观察。

**升级。** S25 的新引擎和 S21～S24 的参考引擎使用不同标识。S25 可接续可确认的旧记录，不改写旧封尾，S24 无法识别新引擎记录。不得带着未处理的 S25 照片降级。启动程序、JSTREAM.MO、语言包、700D_115.sym 及随卡说明需成套使用。未更换原有十卷配方。

## 构建与验证

在 WSL Ubuntu 的工程根目录执行。需本机 ARM 工具链、Python 与已归档的基础源码。整机流程还需要本机 ROM、SFDATA、前代构建和受控的照片副本。脚本以虚拟卡工作。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s25
bash firmware/s25/verify.sh
bash firmware/s25/verify.sh --camera
python3 -B private/organization/s23_queue_test.py
~~~

[构建脚本](../../tools/build_s25.sh)核对上游归档，解压到隔离目录，[补丁](700D.115.patch)和[integrate.py](integrate.py)装入七个源码目录。单独编译 JPEG 和调色，再用 [seal.py](seal.py)比对模块的长度、SHA-256 与机内校验常量。固定版本记录在 [lab_codec.h](src/lab/lab_codec.h)。改变编译器或成像代码时应重新做同图差分、恢复兼容性评审与发布清单核对。构建不会自动改动引擎标识或实卡。

[verify.sh](verify.sh)先按发布清单验证主机、ARM 与内存文件测试。带 `--camera` 时继续机身按键、取景、显影、同图三轮和恢复。正式版照常从本机归档装载，拍摄输入、强制中断、内存和错误注入均在临时副本中执行。测试分段结果与偏差见[发布核验](../../private/organization/s25-tests/README.md)。
