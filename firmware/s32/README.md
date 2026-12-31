# Studio S32 · EOS 700D 1.1.5

[操作与测试](../../docs/studio-s32.md) · [实机记录](../../private/organization/s32-tests/README.md) · [构建清单](release.sha256) · [硬件研究](../../research/s32/README.md)

| 目录 | 任务 |
|---|---|
| [apply.py](apply.py) | S31 之后的集成步骤，按原始代码匹配再写入新构建树 |
| [accel](accel/README.md) | ARMv5TE 流式彩色 JPEG、量化与胶片调色，逐字节验证 |
| [io](io/README.md) | 在同一分配中合并相邻页，保护画布归还与提交前复核 |
| [probe](probe/watch.inc) | 专门试拍时被动读取已有通道活动与路由镜像 |
| [host](host/test.py) | 电脑模拟 DryOS 会话、计时器、越界、迟到和取消 |
| [tests](tests/suite.py) | S31 升 S32、配置保留、拍摄委托、回放、关机与异常恢复 |
| [transition.py](transition.py) | 仅用于指定 S31 到 S32 两份发布清单之间的 USB 差异更新 |

### 构建顺序

WSL 工程根目录执行。程序首次提取锁定版本源码，所有版本补丁仅应用于新树。S32 复用 S31 中文包，保留旧任务的哈希兼容检查。普通构建需要 JSTREAM 对象符合已审核的长度、摘要和校验值。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s32
python3 -Bu firmware/s32/host/test.py
python3 -Bu firmware/s32/host/ram.py
python3 -Bu firmware/s32/tests/suite.py --jobs 5 --extra
python3 -Bu emulation/run.py --build s32 --test
~~~

正式版 87 个文件两次构建一致。启动预留 679,936 字节，比 S31 减少 1,792。内部菜单绘制、诊断及少数非热点控制函数改为 Thumb，保留任务、定时器、模块和 PTP 入口。安装只涉及启动文件、符号表、JSTREAM 和说明，保留 USB 配置与照片。临时带桩构建只用于仿真，不可安装。

### 联机硬件观测

普通试拍仍为操作 10。只有显式指定采样的操作 11 在 Test+ 下能请求一个观测窗口，实际快门仍由电脑按次调用佳能接口。窗口最多 2,500 次，定时器间隔 2 ms，实际间隔还含回调和调度开销。按本机 JPWatch 已使用的通道与时钟状态检查，记录稳定的两端状态、路由镜像和几何。过慢、计时器失败、许可变化或停机时停止。采样中无图像读取，无文件写入，无控制寄存器写入，无内存动态分配。

记录仅在内存中保留到下次显式采样或重启。操作 6 的固定报告长 704 字节，只接受当前许可，最多 16 种稳定组合。电脑端 [digic.py](../../studio-link/digic.py) 再核对长度、版本、序号、范围与保留区。影像结果和报告分别判断，即使报告取回失败也不能据此重拍。

### 复核标准

调试画面来自真实相机离屏渲染。虚拟机可检查 UI 和文件安全，无法验证 DIGIC 5 的真实像素。整张照片验证同时核对文件名、E00、百分比、配方、解码、读回长度、CR2 主图和 JPEG。只在同时保留前后原件时作 RAW 字节一致性结论。
