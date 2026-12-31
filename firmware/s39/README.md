# Studio S39 · EOS 700D 1.1.5

[实测结论](../../docs/studio-s39.md) · [硬件约束](../../research/s39/README.md) · [构建交付目录](../../docs/BUILD.md)

## 日常拍摄

开机后正常使用原有十款配方。无须接线、打开调试或更改相机画质。机内整张显影由 [kernel](kernel/) 优化后的 JSTREAM.MO 处理，改进 IDCT、调色中间值及高光路径，不改变 LUT 数据、Q95 输出目标、验收及发布顺序。兼容通过旧校验的 S36 至 S38.1 未完成票据。改动的四项为启动程序、符号表、JSTREAM.MO 与 READ.ME，须配套安装。

[band.c](band.c) 与内核一起按需装入。无人发出受限的试验命令时，普通显影不申请试验缓冲、不读取 3245、不调用硬件试验入口。构建时分别固定内核和完整模块的散列。保留 ROM 及佳能菜单。正常拍摄无须开放 USB 授权。

## 独立实机验证

[trial.inc](trial.inc) 仅接受已有 Upload+、Test+ 且机身空闲的 USB 一次请求。输入限定为 3245 基础 JPEG 备份的首带，去掉元数据后校验 SHA-256。调试命令不接收照片、地址、函数指针、文件名或主机给出的图像参数。相机不写照片。输入必须匹配本机原始备份，换卡或文件缺失时应退出。

一张 5184 × 56 的实拍色带经原厂 ImagePlay 解码，保留有符号 UYVY。十次调色均以 5184 × 3456 初始化各自状态，前 43 行只填充前瞻，接下来的 8 行开始输出。第 11 和第 12 次编码复用第 8 款的像素副本，比较另外两档原厂表。每次请求有不同输入、输出、长度和回调记录。地址、页内容、上下边界及服务状态分别核验。测试不写硬件寄存器，也不接管中断。

试验结束前不要拍照、拔线、开其他相机软件或更改模式。机内报告有效后方可读图。即便归还成功也保留 DMA 空间，须正常关机再开机。命令超时不要重发，可用只读的 `field.py read` 复核。数据仅保存在本机 private 目录。

## 复现

Ubuntu 使用原工作区环境，根目录执行以下命令。构建与仿真不需要连接实机。实拍夹具只在本地可用。

```sh
source ~/ml700d-work/env.sh
bash tools/build.sh s39
python3 -B firmware/s39/host/test.py
python3 -B firmware/s39/host/ram.py
python3 -B firmware/s39/host/irq_stack.py
bash firmware/s39/host/band.sh
python3 -B emulation/run.py --build s39 --test
python3 -Bu firmware/s39/tests/suite.py --jobs 4 --extra
```

Windows 上 `python -B firmware/s39/transition.py plan` 只检查本地版本。stage 限定 S38.1 的 37 个文件完全匹配及空暂存区，自动备份和回读。安装须使用机身的两次 SET。finish 只在 S39 清单一致且暂存包与本次更新逐字节一致时清理。保留读卡器恢复途径。
