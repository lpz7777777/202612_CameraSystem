# Studio S28 · 连拍显影内核与传输调度

[机身操作](../../docs/studio-s28.md) · [实机基准](../../private/organization/s27-field/README.md) · [发布核验](../../private/organization/s28-tests/README.md) · [86 项清单](release.sha256) · [发布包](../../build/700D.115-s28/)

## 核心实现

| 范围 | 实现与证据 |
| --- | --- |
| JPEG 与调色 | [定点 JPEG](accel/README.md) · [调色、颗粒、光晕](color/README.md) · [硬件接口验证](io/hardware.md) |
| 分配 | [工作区策略](memory/README.md) · [申请与释放](src/lab/arena.inc) · [双段 IJG](memory/split.py) |
| 传输 | [CR2 流式组装和校验](io/README.md) · [校验循环](src/lab/byte_sum.inc) · [ARM 差分](test_sum.py) |
| 显影 | [中心与操作](src/lab/README.md) · [工作线程](src/lab/lab.inc) · [双张状态机](src/lab/burst.inc) · [调度边界测试](test_burst.py) |
| 文件安全 | [记录和恢复](src/storage/README.md) · [故障仿真](../../private/organization/s28-tests/README.md#中断恢复) · [主机存储回归](test_storage.py) |
| 系统 | [运行时](src/runtime/) · [软件延迟](src/runtime/latency.inc) · [日志生成](src/runtime/rt_log.inc) · [日志解析](../../tools/s28_log.py) |
| 界面 | [仪表与 Q](display/README.md) · [控制](src/controls/) · [菜单](src/menu/studio_tools.inc) · [中文](io-labels.txt) · [取景](LIVE.md) |

### 与 S27 的差异

**内存。** [启动常驻表](ram/README.md)沿用普通内存，S28 的小堆比 S26 多 15,360 字节，比 S27 少 1,024 字节。保留严格的拍摄池准入线。[LUT 装载](src/lab/lut.inc)整块不足时分 3～11 页。未发布 JPEG 在校验阶段重借 DMA 缓冲失败时也可[原位等候](src/lab/pressure.inc)，释放临时内存并在重做前复核来源。已发布或数据损坏不走这条路径。

**成像。** 3163～3171 九张 Kodak Gold 200 使用同一份原件分别处理，完整 JPEG 含 EXIF 与缩略图逐字节相同。编解码和胶片渲染合计从 38,889,013,836 降至 37,495,557,991 个 ARM 指令槽，减少 3.58%。其中调色减少 4.92%，其余减少 2.76%。计数不含文件系统、CR2、排队和等待，不能作为机身用时。

**CR2。** 对齐读取沿用原设置。按可用内存使用 2～8 页，每个请求最大 64 KiB，保留完整读回校验。3166～3171 离线重放中，能用满八页时生成阶段读写方向切换从 2,920 次降到 790 次，校验阶段文件间切换从 5,762 次降到 892 次。请求字节数未减少，实机页数和耗时见下一轮日志。硬件编解码接口仍未启用。

**调度。** 稳定的自动任务可以复用登记时的第一次长度观察。空闲时允许一次慢传输抵扣一次定期休眠，禁止连续抵扣，逐行保留快门和前台让行。[调度测试](test_pace.c)覆盖计时回绕和响应。队列按已登记文件大小和当次开机的实测时间更新估算。

**升级。** S28 可接续通过校验的 S21～S27 记录，沿用原引擎编号和回执格式。S27 及更早版本不识别 S28 新任务。队列清空并核对异常记录后再降级。启动程序、JSTREAM.MO、语言包、700D_115.sym 及随卡说明成套使用，十卷配方未变。

## 构建与验证

在 WSL Ubuntu 的工程根目录执行。需本机 ARM 工具链、Python 与已归档的基础源码。整机流程还需要本机 ROM、SFDATA、前代构建和受控的照片副本。脚本以虚拟卡工作。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s28
bash firmware/s28/verify.sh
bash firmware/s28/verify.sh --camera
python3 -B private/organization/s23_queue_test.py
~~~

[构建脚本](../../tools/build_s28.sh)核对上游归档，解压到隔离目录，[补丁](700D.115.patch)和[integrate.py](integrate.py)装入各模块，[常驻表集成](ram/apply.py)检查启动顺序。单独编译 JPEG 和调色，再用 [seal.py](seal.py)比对模块的长度、SHA-256 与机内校验常量。固定版本记录在 [lab_codec.h](src/lab/lab_codec.h)。改变编译器或成像代码时应重新做同图差分、恢复兼容性评审与发布清单核对。构建不会自动改动引擎标识或实卡。

[verify.sh](verify.sh)先按发布清单验证主机、ARM 与内存文件测试。带 `--camera` 时继续机身按键、取景、显影、同图三轮和恢复。正式版照常从本机归档装载，拍摄输入、强制中断、内存和错误注入均在临时副本中执行。测试分段结果与偏差见[发布核验](../../private/organization/s28-tests/README.md)。
