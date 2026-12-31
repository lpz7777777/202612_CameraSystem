# S36 · 700D.115 彩色 JPEG 多段编码

[独立实验](segmented.py) · [回归](check.py) · [结构化结果](../../../private/organization/s36-tests/segmented.log) · [上轮的单块启动与撤销](../../s35/encode/README.md)

## 两条不同时发生的事件

控制器在私有 ARM 进程中使用原厂多段输出和双半幅输入。W22 首段采用 0x20000001。首段完成后原生内存组可以单独启动 W22，控制字为 0x20000003。R28 后半幅有自己的完成和源就绪条件，两种先后次序均可在控制器回放中完成。机身采样因此不再把两个地址的变化视为同一事件。

如果 JP 刚报结束，满段通知才到，写端还会再启动一次。此时读到 0x20000006，直到单独收到末端排空通知，写端控制字才回到零。该情况已在离线模型复现。输入通道未确认停止、旁路通道未确认停止、输出端未排空这三种情况全部保留在隔离实例，不能向拍摄系统归还缓冲。未把它们作为实机超时的恢复方法。

## 输出和停止的边界

- 一段、两段、四段和八段都按控制器实际请求顺序复制同一个 6,814,565 字节的已知 JPEG 码流，逐段检查双侧 4 KiB 哨兵、未用尾部和重组结果。字节由已验证的成片提供。这个实验验证分段协议，不能证明 JP 能生成这些字节。
- [整图流程](../field/bridge.py)以另一条路径用 S36 发布模块重放三张实拍。每张 1,296 个 1728 × 8 块，经独立 IJG 编码、重排及拼接，与历史成片核对。JP 算术仍为软件模拟。三个结果分别见 [3163](../../../private/organization/s36-tests/bridge3163.log)、[3171](../../../private/organization/s36-tests/bridge3171.log)、[3200](../../../private/organization/s36-tests/bridge3200.log)。
- 原厂编码回调注册只写四项表的首尾。解码注销只复位前三项。热态中间两项非零仍然合法，S36.1 覆盖冷态、热态和撕裂表的拒绝检查。表恢复默认值只说明登记状态，无法确认硬件中断已排空。

在根目录载入现有 WSL 环境。实验需要本地原厂材料与已知照片，不与 USB 或实体卡通信。

~~~sh
source ~/ml700d-work/env.sh
python3 -B research/s36/encode/check.py
python3 -B research/s36/field/bridge.py --no-cost
python3 -B research/s36/field/bridge.py --no-cost --gold 3163
python3 -B research/s36/field/bridge.py --no-cost --gold 3171
~~~
