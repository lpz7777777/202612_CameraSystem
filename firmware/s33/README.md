# Studio S33 · EOS 700D 1.1.5

[机身操作](../../docs/studio-s33.md) · [本机验收](../../private/organization/s33-tests/README.md) · [硬件路线](../../research/s33/README.md) · [87 项摘要](release.sha256)

## 从源码到相机

构建脚本解包固定的上游源码，按版本应用到 S32，再运行 [S33 集成](apply.py)。仅操作新的编译树。普通发布严格检查独立的 JSTREAM 模块、启动映像、符号和文件清单。沿用 S31 中文包与 S32 的 CR2 读写，旧任务的引擎校验仍然有效。

| 部分 | 变化与验证 |
|---|---|
| [显影内核](accel/README.md) | 用 ARMv5TE 改写 IDCT 行循环、短矩阵、熵编码和高光分支。保留十种胶卷、色表、颗粒、JPEG 量化和分辨率 |
| [内存](heap/README.md) | 4 个定长请求槽处理拍摄池迟到回调。冷路径缩小，保留 1,560 项旧模块符号。机身保护线和桌面试拍余量不变 |
| [指令切换](heap/interwork.py) | 构建时检查低地址 ARM 函数。另用 ELF 映射验证 Thumb 直接分支。压缩后的启动预留为 669,696 字节，比 S32 小 10,240 字节 |
| [通道记录](probe/watch.inc) | 指令 11 在长期开启的 Test+ 下安排一次最多 5,000 次的被动采样。定时器读状态和路由镜像，不申请通道 |
| [小堆记录](probe/heap.inc) | 指令 10、11 的 Test+ 交接可开启一次内存观察。回调仅取空闲字节，任务取九个阶段的快照，不在照片中添加诊断信息 |
| [电脑模拟](host/test.py) | 真实生成代码接模拟设备，含撤权、回放、超时和任务错配。ASan 与 UBSan 检查 |
| [整机测试](tests/suite.py) | 700D QEMU 运行发布版本和独立回调桩，覆盖权限、升级、队列、回放、关机和文件变化 |
| [USB 交付](transition.py) | 只接受精确 S32 到 S33 的四文件差异包。安装前后各核对 37 项，安装动作保留机身两次 SET |

## 重建与回归

在 Ubuntu WSL 的工程根目录运行。全机仿真依赖本机的 700D ROM、SFDATA 和个人测试素材。模拟介质与实机隔离。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s33
python3 -B firmware/s33/heap/interwork.py
python3 -B firmware/s33/heap/test_arm.py
python3 -B firmware/s33/host/test.py
python3 -B firmware/s33/host/ram.py
python3 -Bu firmware/s33/tests/suite.py --jobs 4 --extra
python3 -Bu emulation/run.py --build s33 --test
~~~

电脑端只读检查可执行 `python -B -X utf8 studio-link/bench.py`。使用正式发布清单做离线核验可执行 `python -B -X utf8 firmware/s33/transition.py plan`。需要明确的单次拍摄请求才会调用佳能快门。控制端不自动重复发送。

## 记录格式

旧版 S32 的 704 字节仍由同一个[电脑端解码器](../../studio-link/digic.py)支持。S33 的 D5 记录沿用项目编号 0x81200532，固定 1,040 字节，头部 20 个小端字，之后至多 24 行，每行 10 字。首末 tick 共用一个字，读写编号和活动标志共用一个字。R28 同时观测 W21、W22，不能把两组 R28 行直接累加。几何字段描述配置，不能据此断言地址、像素或实际的压缩文件长度。

小堆记录用独立编号 0x81200533，固定 284 字节。8 字头绑定交接序号、快门前文件号、拍摄序号、两次空闲值、有效位图及完成文件号。每个有效阶段 7 字，依次为时间、原生空闲、在用块数及峰值、ML 小堆在用量和块数及峰值。空缺的位置保留零，电脑不会当作空闲为零。前后照片号、许可、序号或长度不合即拒收。后一条新交接覆盖当前记录。一般拍摄不会主动启动通道采样。
