# Studio S38 · 700D 1.1.5 独立 JPEG 色块实验

[实现](trial.inc) · [Windows 调用](field.py) · [逐样本比对](host/judge.py) · [固件清单](release.sha256) · [研究记录](../../research/s38/README.md)

日常拍摄、胶片配方、自动排队、JSTREAM.MO、备份和 CR2 发布规则沿用 S37.1。升级包只有启动程序、符号表和版本说明。测试不写 ROM，不保存测试照片，不发快门。关闭「USB 试拍」或「USB 长期」会停止授予新任务。开启 Test+ 时只连接可信电脑。

## 机身实验

Windows 端主动发起一次 Studio Link 动作 12。需要本次启动尚未执行其它遥控动作、Upload+、Test+、机身闲置、无待处理照片或升级包、电量至少两格、可用小堆至少 20 KiB。使用原厂 USB 锁定的拍照模式，单张驱动。机身只接受内置合成 JPEG，电脑不能指定图像地址、操作码、输出大小或文件。普通试拍、回放和显影都不会自行调用。

1. 新任务检查 ImagePlay 服务状态、所有权、授权、供电与内存。预留一段连续的非缓存区，首地址按 256 字节对齐。五段 4096 字节保护区分别包围 16 KiB 源、两张各 38,400 字节的独立图和 256 KiB JPEG 目标。源图有效长度为 1,793 字节。
2. 通过原厂消息 1 提交解码。回调只留时间、返回值和次数。任务收到通知后用原厂函数交回消息。核对所有 160 × 120 像素的亮度和每对像素的两项有符号色度，任一项偏差超过 2 则停止。
3. 独立副本上将 Cb 减 5，亮度加 8，Cr 加 5。这个已知变化用来判断编码器是否真的读到修改后的图。通过原厂消息 7 提交编码，检查哨兵、有效长度、SOI、EOI、回调次数与保护区。
4. 上位机各读两遍，按原始 4:2:2 平面验证输入、处理后图和未调色负对照。1 ms 的状态采样可以漏掉小图，需结合消息签收、保护区及 JPEG 内容研判。

发起实验后，本次开机的后续 Studio 遥控动作和文件传输被冻结，只保留状态和报告等读取入口。整块试验内存和源 suite 留到关机。无回调时不回收消息、重新提交或复用。任务等通知有时限，但原厂内部取锁、排队和释放仍可阻塞。脚本超时后只可读取状态。正常关机再开机才恢复全部功能。试验期间不要录像、进入回放、操作按键或拔线。

## 复现

Ubuntu 中先加载 `source ~/ml700d-work/env.sh`。S37.1 与更早的本机基线、相机私有 ROM 和仿真目录都需存在。

```bash
bash tools/build.sh s38
python3 -B firmware/s38/host/test.py
python3 -B firmware/s38/host/linked.py
python3 -B firmware/s38/host/ram.py
python3 -B firmware/s38/host/irq_stack.py
python3 -B emulation/run.py --build s38 --test
python3 -Bu firmware/s38/tests/suite.py --jobs 4 --extra
bash research/s37/decode/build.sh
python3 -B firmware/s38/host/judge.py
```

Windows 端 `python -B firmware/s38/transition.py` 默认只算差异。使用 stage 时检查 37 项旧文件并备份，安装必须在机身核码。安装后先用 finish 核对 37 项并清除本次匹配的暂存包。实机使用 `python -B firmware/s38/field.py start`，只读重连用 `read`。将脚本输出的实测文件夹作为参数交给 Ubuntu 中的 `python3 -B firmware/s38/host/judge.py`。真实结果在本地 private 目录，不能用模拟结果代替。
