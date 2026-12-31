# 700D 原厂独立缩图 · 1.1.5

[六次实机结果](quality.md) · [离线 ARM 请求流程](arm.py) · [电脑端测试](test_field.py) · [控制台脚本](field.py)

先用 [Microsoft WPD 发布的查询接口](https://learn.microsoft.com/en-us/windows/win32/wpd_sdk/wpd-command-mtp-ext-get-supported-vendor-opcodes) 读取相机上报的操作。命令号和属性编号来自 [WpdMtpExtensions.h](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/WpdMtpExtensions.h)。具体图像含义和尺寸来自本机 700D 1.1.5 的处理程序、ARM 回放和真机返回值，微软文档只描述传输层。

本机上报的 130 个厂商操作包含 0x912D、0x912E、0x912F。先运行一次不触发快门的 5 秒空窗。实测时仅使用已验证的 100CANON/IMG_3244.JPG 对象。测试程序锁定 S37.1、当前文件号、Test+、空队列、机身状态、至少两格电和 20 KiB 小堆，不重扫卡上其它照片。输入散列字段取自本地同号基线，单凭字段相等无法证明重读相机原件。

- 0x912D 请求原厂 ReDevelop 的内存缩图。实机返回宽、高、有效 JPEG 长度。两个分支分别为 640 × 480 和 1632 × 1088。约 1.25 秒的等待时间包括读取源 JPEG、服务端准备以及 USB 请求开销。
- 0x912E 读取同一已完成对象的有效范围。每次最多 16 KiB，短读立即停止。脚本拒绝直接使用分配容量当文件长度。
- 0x912F 只对刚确认成功的任务执行一次。即使传输或解析失败也会走释放路径，遇到不明确的提交结果不重试。

实测 6 次均返回完整彩色 JPEG，结束后原厂释放命令都成功。抓到 JPEG 解码回调登记、缩放和编码期的硬件活动。没有接管设备或修改相机存储。最后一段 IRQ 采样不能代替真正的完成回调，也不代表直接调用了 S38 的机内接口。

```powershell
python -B research/s38/resize/test_field.py
python -B research/s38/resize/quality.py
```

在 Ubuntu 下使用 `python3 -B research/s38/resize/arm.py`，它实际执行本机请求、分支和回调代码，模拟系统服务、外设和返回尺寸。实机数据保存在 [private 目录](../../../private/organization/s38-tests/resize/)。相机升级后不应重放针对旧对象的提交。
