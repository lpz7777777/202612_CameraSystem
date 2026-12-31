# 700D.115 · S36 影像管线研究

[实拍汇总](../../private/organization/s36-tests/field.html) · [部署范围](../../docs/studio-s36.md) · [下一步](../../docs/studio-next.md)

| 问题 | 已验证 | 仍缺的证据 |
|---|---|---|
| [输入与写端分段](encode/README.md) | R28 更换源图与 W22 更换输出缓冲可先后独立发生。原厂代码回放和实机均出现续段模式 | 两个输出段末尾的内存可见性 |
| [主动解码与可靠停机](decode/README.md) | 独立 ARM 调用与原厂入口的 137 次总线写、64 次直接读写和 7 组描述符相符。31 组独立用例和 5 轮复用，穷举复位低九位的 512 个状态 | 原厂单例与其它任务互斥、JP 空闲、等待中断和缓存同步 |
| [色图与完整输出](field/bridge.py) | 合成缩略图 38,400 个样本最大差一级。三张全幅输入各 53,747,712 个 RGB 值和 1,296 块重组通过 | 独立调用物理外设生成的真实色图与整图字节 |
| [调色与复用](grade/README.md) | [发布模块](../../firmware/s36/accel/README.md)对十张存档照片输出一致。两个额外的 8 KiB 缓存原型收益随场景变化 | 优化需以机上耗时为准 |
| [持续拍摄](memory/README.md) | 八种离线保留模式，共 1,024 次转入。机身记录分开统计拍摄和显影 | 长时实机淘汰需要天然达到阈值的样本 |

## 复核顺序

在 Windows 工程根目录执行 python -B research/s36/field/verify.py，复核 3230～3236 的 [验收记录](../../private/organization/s36a-tests/acceptance.log)。仅重读本地材料，重新生成报告，不拍摄。

1. 先看 [时序](field/timeline.py) 与 [文件长度](field/counts.py)。前者保留时钟关闭区间和缺测，后者以相同编号文件逐项核对，两张建模，一张复测。保持记录的 1,000 µs 是重设定时器的间隔，不是精确相邻时间戳。
2. [自主解码](decode/verify.py) 和 [多段编码](encode/check.py) 只在本地仿真运行。外设、输入、事件到达由宿主提供。没有通过 USB 写寄存器、接管实机任务、替换原厂 ROM 或直接调用未验证的硬件入口。
3. 机器上的普通拍摄只执行已验证的 ARM 调色与软件 JPEG。观察到的原厂 JPEG 引擎在拍摄阶段工作，不能把这些通道时间算成 Studio 显影耗时。

体系背景可参阅 [Magic Lantern as a Platform for Digital Photography Research](https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/ei/36/7/ISS-292)。通道判断和版本结论依据本机固件与实验数据。
