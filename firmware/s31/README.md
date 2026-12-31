# S31 · EOS 700D 1.1.5

[使用与撤销](../../docs/studio-s31.md) · [验收](../../private/organization/s31-tests/README.md) · [发布清单](release.sha256) · [离线升级计划](transition.py)

在 WSL 工程根目录加载原工具链后执行 `bash tools/build.sh s31`。[构建入口](../../tools/build_link.sh)每次从干净源树叠加到 S30.2，再执行 [apply.py](apply.py)。输出按文件核对 87 项。勿在有未核实实机包的情况下替换发布目录或清单。

## 许可、调试与外设

* [机身入口](capture.inc)的 studio.usb.capture 独立保存，默认 0。只在持久 Upload 和有效配置同时存在时恢复 lab=3。文件开关或调试开关改变会撤销试拍。连接、恢复配置、查看或画面导航都不安排快门。
* [操作 10](permit.inc)用原有序号与会话复核机身状态，只批准一次交接，间隔至少 12 秒。Shot x1 交接后变为 Panel，Test+ 保留。操作 9 的魔灯快门仍仅限 Shot x1。授权交接后先关闭 WPD，再由 [电脑端](../../studio-link/review.py)记下本次尝试并单独调用佳能接口。机身批准和佳能确认都不能单独证明文件写入成功。
* [bench.py](../../studio-link/bench.py)只在显式给出参数时申请一次曝光。回读进度、文件名、配方、完成结果及 JPEG。图像尺寸和长度外，实拍验收还独立读取 CR2 和 JPEG 对照主预览。实拍后根据拍摄阶段的占用变化，电脑端试拍门槛设为 17 KiB，机身显影保留 16 KiB。
* 联机状态新增 small、wait、stage、tries。USB 锁解除后，等菜单、弹窗和非拍摄对话框退出，再让仪表重绘。离屏截图无法证明拔线后液晶的实际显示。

## 内存与显影

[私有函数](compact.py)按 ARMv5TE 互操作规则选用 Thumb，保留任务入口、启动和中断处理。启动预留从 687,104 降到 681,728 字节，减少 5,376 字节。启动预留与运行时小堆是不同指标。

[软件内核](accel/README.md)逐字节验证 JPEG。[CR2 预读](io/README.md)自动分块可暂借画布尾部，成功时 cr30.stop_mask 含 32。初始页数、末页数、批次和耗时应一起看。借页不改变原件身份判断、提交前复核及恢复路径。[硬件研究](../../research/s31/accel/README.md)记录输出界限与仍缺失的验证，日常路径保留软件编码。

## 验证与升级

[主机测试](host/README.md) · [整机与异常回归](tests/README.md) · [内存检查](../../private/organization/s31-tests/ram.log) · [桌面测试](../../private/organization/s31-tests/desktop.log)

Windows 工程根目录运行 `python -B -X utf8 firmware/s31/transition.py plan` 仅作离线比较。stage 仅用于 S30.2 到 S31 的已核准更新，先回读比对 37 项，再暂存差异包。安装需机身核码并重启。verify 只读核对。finish 只在运行 S31、备份匹配且暂存内容与计划逐字节完全相同时才清除该包。保存安装前的完整 37 项备份，读卡器作为离线恢复手段。联机备份不含 DCIM。
