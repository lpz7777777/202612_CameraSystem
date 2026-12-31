# EOS 700D S21 主机回归测试

在 WSL Ubuntu 的工程根目录运行。需要 Python 3、GCC、AddressSanitizer 和 UndefinedBehaviorSanitizer。脚本在临时目录编译并执行，成功时输出 `PASS` 且退出码为 0。测试把相机文件系统放在内存里，电脑无需插 SD 卡。

```bash
set -e
python3 -B firmware/s21/test_pending.py
python3 -B firmware/s21/test_preview_faults.py
python3 -B firmware/s21/shutdown/test_shutdown.py
```

## 持久队列

[test_pending.py](test_pending.py) 编译包含 [pending.inc](pending.inc) 的模拟程序。它用合成文件和确定的事件顺序覆盖以下情况。

- 在 JPEG 发布前或发布后重启。已经发布的 JPEG 只续做 CR2，不重复显影。64 个记录分两批进入容量为 32 的队列，检查跨位图边界时是否漏发或重复。
- 删除、更换照片或备份，损坏记录或回执，模拟卡槽变化、内存不足、队列满、读写不完整。文件接口只允许创建和删除指定格式的 PND、JOK 记录。
- 在菜单取消任务后先拍下一张，稍后执行清理。验证新任务仍可写回执。再测工作线程忙、连续取消、清理中断、恢复扫描查询文件大小时发生取消，以及取消时分配内存失败。
- 打开或创建文件后立刻收到关机通知。检查程序关闭句柄，不继续读写。

## CR2 布局和回放干预

[test_preview_faults.py](test_preview_faults.py) 直接编译 [cr2_preview.inc](cr2_preview.inc) 和 [stream.inc](stream.inc)，依赖本地只读样本 `private/camera/s15-new/DCIM/100CANON/IMG_3089.CR2` 和同名 JPEG。两个源文件均只读，所有修改落在内存副本。

共 92 次模拟。使用 8、16、32、64 KiB 四种缓冲完成正常流程，另测 20 种 JPEG 元数据拼接边界、30 个故障及重启分支、3 个关机时点和 35 个回放干预场景。逐字节比较 RGB、RAW 和 JPEG 图像流，验证主预览起点不变、指定三个目录字段以外的头部保持原样，并检查满缓冲写入按 512 字节扇区对齐。另测长度 0 至 513 字节的逐字节单比特差异检测。

回放在写入和复核各三个区段及最终提交前触发，共七个时点。每次分别删除 CR2、删除 JPEG、两者都删、替换相同大小但头部不同的 CR2 或 JPEG。35 次均要求原始文件句柄已关闭、重命名次数为零，且 DCIM 保持用户操作后的状态。

## 关机信号

[shutdown/test_shutdown.py](shutdown/test_shutdown.py) 从 `~/ml700d-work/s20.path` 指定的 S20 构建目录只读复制所需源文件，应用 [shutdown/apply.py](shutdown/apply.py)，抽取实际回调与工作线程检查逻辑。验证 GUI 事件 89、91、95，暂时性提示的过期，传感器清洁状态，关机通知 0、3、4，紧急停止，工作线程唤醒，停止写入和计时器回绕。

## 范围

这些测试检查指定代码和模拟时序。它们无法确定真实卡控制器的写入完成时间，FAT 两次重命名之间仍存在断电窗口。另见本机私有的 [MetaCtg 例程核对记录](../../private/organization/s21-inspect/ctg.md)。原厂索引例程的仿真使用本机固件与实拍副本，独立于上述三项主机测试。
