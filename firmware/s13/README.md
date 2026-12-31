# Studio S13 · 显影启动时的内存与故障诊断

[相机操作与错误码](../../docs/film-s13.md) · [S12 处理流程](../s12/README.md) · [构建叠加脚本](../../tools/apply_s13.py)

## 现场与对照

S12 在两次 RAW+JPEG 拍摄后很快报错。两个 5184×3456 的 4:2:2 JPEG 均保有可用的 160×120 缩略图。拍摄设置符合 Fuji C200，卡上 81 个发布文件与本机 S12 一致。两张照片均未留下进阶备份或临时结果。S12 将多个失败状态合并成 `LUT ERR`，进度又按 5% 取整。无法从卡上追溯当时具体的失败行。

- 两个输入经过主机程序、ARM 和模拟机身测试均能完成全图和缩略图处理。ARM JPEG 区最高使用 237,136 字节，低于 327,680 字节容量。
- S12 模拟机身把首选分配所需的余量增加 64 KiB，相当于可用额度减少相同字节，三档读写页全都申请失败。在额外 96 KiB 下，JPEG 区申请即失败。两次均复现 0% 和状态 6，临时图未创建。此实验验证了一条高度吻合的失败路径，无法排除机身当时的其他原因。
- [旧版测量](../../private/organization/history/s13/s13_measure_s12.log)显示加载 JSTREAM 时，链接器单次申请 1,496,400 字节，使用拍摄内存。ML 的 tccrun.c 为每个带重定位信息的区段额外保留 10 KiB。原模块有 139 个这样的区段。[合并脚本](codec.ld)在裁掉未使用代码之后合并同类区段，只留一个需重定位区段。相同编解码算法的新模块只需 81,808 字节重定位空间，单次请求减少约 94.5%。这不是总显影内存降幅。

## 新版改动

1. [模块加载](lab_loader.inc)沿用魔灯手动指定重定位缓冲的方法。先核对文件尺寸和校验值，加载匹配的符号表，获取七个函数地址，然后卸载链接器。可执行代码保存在普通内存。装载前后保留对大小和分配的检查。
2. [显影任务](lab.inc)先分配 JPEG 工作区和读写页，再分配 LUT。常规路径优先使用普通内存，并为佳能保留至少 1 MiB 的 AllocateMemory 余量。内存紧张时允许受限的拍摄池临时分配，不启用 SRM。读写缓冲不足则改用两页各 8 KiB。启动时短暂内存失败先释放，再等待约 600 和 1200 毫秒重试。
3. [暂停](pause.inc)支持只归还读写页，按原进度恢复。普通半按和继续拍摄仍按行暂停。若 JPEG 区也需要归还，不能把带指针的编码器跨地址恢复。必要时清理本次临时图，等退出佳能菜单或取景再重新处理同一队列项。拍摄事件监测及查看器沿用 S12。
4. [错误记录](lab_errors.inc)在显影线程中写本地 `ML/FILM/S13.LOG`，只记录异常和使用备用路径的任务。含文件名、卷号、阶段码、状态、进度、普通堆、最大连续块、小堆、备用路径、重试与重开次数。`pool` 按位表示 JPEG 区和读写页使用了备用分配策略，分配器会再按余量选择内存池。无像素、定位或相机序列号。正常路径成功时不写日志。
5. 沿用 S12 的文件安全检查。新拍前验证名称空闲，进阶文件关闭后重读整文件，对照尺寸、校验值和 JPEG 首尾，再备份并替换。两次改名之间断电仍有风险。遇到 E78 先核对 BACKUP。

## 验证

| 仿真或对照测试 | 结果 |
| --- | --- |
| [整机界面](../../private/emulation/700D-88mgpxis/)及 [正式程序手动显影](../../private/emulation/s13-develop-9yneoewc/) | 十卷、重复处理、配方缺失、损坏 JPEG 和恢复通过 |
| [3085 常规](../../private/organization/history/s13/s13_real_3085_normal.log) 和 [3086 拒绝全部首选缓冲](../../private/organization/history/s13/s13_real_3086_pin.log) | 两张均与参考输出逐字节相同，分别为 7,792,440 和 7,802,345 字节，虚拟卡基础备份完整 |
| [完整基准](../../private/emulation/s13-auto-_faigg62/)、[常规断点](../../private/emulation/s13-queue-wf68rqsp/)、[仅备用读写页](../../private/emulation/s13-queue-1n0hnmhl/)、[强制低内存](../../private/emulation/s13-pressure-b7p64zwy/result.json) | 四种路径首张 SHA-256 完全相同。三组队列测试均保留四张基础图、跳过已有编号、清空临时输出。最紧张时重开一次 |
| [暂时无内存](../../private/emulation/s13-auto-sprux2es/S13.LOG) 和 [持续无内存](../../private/emulation/s13-auto-1vk6f6pg/S13.LOG) | 前者重试一次成功，后者两次后报 E65，原件保留 |
| [缩略图缺失](../../private/emulation/s13-auto-rwwe8sy2/S13.LOG)、[备份已存在](../../private/emulation/s13-auto-dkbebsw6/S13.LOG)、[最终改名失败](../../private/emulation/s13-auto-dow6pik_/S13.LOG) | 分别为 E53、E75、E77，输入和已有备份未被覆盖 |

自动拍摄和内存故障由临时树注入快门事件或分配失败。测试代码没有写入发布版。模拟机身不能验证实体 SD 卡时序、真实连拍速度、佳能回放缓存或接镜头后的实际内存。首次实机试拍按[操作说明](../../docs/film-s13.md)执行。

## 复测

WSL 下从项目目录运行。构建将更新同名输出目录，先留存已发版文件及对应 WSL 构建树。以下示例的基准文件来自本次测试，重新生成后将变量改为实际输出。

```bash
source ~/ml700d-work/env.sh
bash tools/build.sh s13
python3 -B tools/arm_test.py --s13
python3 -B emulation/run.py --build s13 --test
python3 -B emulation/s13_develop.py
python3 -B emulation/s13_auto.py --side 864 --timeout 120
baseline=private/emulation/s13-auto-_faigg62/DCIM/100CANON/IMG_0001.JPG
python3 -B emulation/s13_queue.py --baseline "$baseline"
python3 -B emulation/s13_queue.py --borrow-dma --baseline "$baseline"
python3 -B emulation/s13_pressure.py --baseline "$baseline"
for fault in memory transient exif existing publish; do
    python3 -B emulation/s13_auto.py --fault "$fault"
done
```

this software is based in part on the work of the Independent JPEG Group
