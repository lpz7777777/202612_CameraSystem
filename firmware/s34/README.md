# Studio S34 · 700D.115 构建和测试

[用户说明](../../docs/studio-s34.md) · [硬件研究](../../research/s34/README.md) · [本机记录](../../private/organization/s34-tests/README.md) · [固定清单](release.sha256)

## 构建

在工程根目录使用配置好的 Ubuntu 环境。保留已有 S33 目录。新目录由 [补丁](apply.py) 从完整依赖链生成，独立重建可在末尾另传输出目录。不要并发做两次正式构建。

```sh
source ~/ml700d-work/env.sh
bash tools/build.sh s34
cmp build/700D.115-s34.sha256 firmware/s34/release.sha256
python3 -B firmware/s34/transition.py plan
python3 -B firmware/s34/host/test.py
python3 -B firmware/s34/host/ram.py
python3 -B firmware/s33/heap/test_arm.py --tree "$(cat ~/ml700d-work/s34.path)"
python3 -B firmware/s34/heap/test_arm.py --virtual
python3 -B firmware/s34/tests/suite.py --jobs 4 --extra
python3 -B emulation/run.py --build s34 --test
```

Windows 上运行 `python -B -X utf8 -m unittest discover -s studio-link`。更新工具 [transition.py](transition.py) 默认只校验 87 文件和差异包。stage 先把相机可读的 37 项备份到新目录，强制比对源版本后才暂存。由用户在机身核码和重启。verify 保留暂存，finish 只清理身份、长度和全文都一致的本版包。程序不代替机身确认，不改 DCIM、CR2 或 ROM。

## 机内变化

- [内存](heap/heap_owned.inc) 依据 700D.115 链接边界、系统区间、标记和分配器记录，最多走 640 个块。遍历连续地址，只比较空闲链表指针。两遍不一致或结构异常仅丢弃该统计，不干涉拍摄。按类型汇总占用，输出不含地址与图像内容。
- [时序](probe/heap.inc) 只在任务内读取分类。开机约 5 秒后有一次空闲采样，另存最近一次不属于当前交接的任务、SDK 交接、佳能完成、记日志、空闲与本次读取的状态。第 1 槽名为 local，下一次 SDK 交接可能把它更新为上一张已完成的 SDK 任务。桌面仅在交接序号为零、恰好完成第一张并且文件号连续时对它计算开机差值。恢复任务也可能推进序号，应结合实际操作判断。原有属性回调仍只读空闲数。对外复制分类快照短暂保护，遍历不关中断。
- [固定存储](probe/storage.h) 在已检查的表区保留 4 KiB，包含 3,200 字节通道、284 字节时序、592 字节归属、4 字节历史和对齐预留。启动保留区比 S33 大 1,536 字节。表分配失败或权限撤销后无法使用新增采样，拍摄保护阈值保留。
- [硬件观察](probe/watch.inc) 仅在 Test+ 的指令 11 中启用。每 1 ms 请求一次，共 5,000 次，回调执行时间另计。R28/W22、R28/W21、R13/W20、R25/W18 各自拥有 16、10、6、24 条聚合行，双端活动保留尾部容量。记录最近一次切入索引 7 的变化，时钟关闭时清历史。双读检查通过后才保留首次匹配的 flags 和五个跨度。单次超过 350 µs、满 64 次后平均超过 60 µs、授权变化、进入实时取景或关机等情况中止。读取不配置 EDMAC。
- [解析和校验](../../studio-link/sample34.py) 按序号、文件号、状态、时间窗、组、计数和未用区逐项核对。错误不会再发快门。机内未包含离线实验驱动。旧版时序接口和符号表调用约定保留。
