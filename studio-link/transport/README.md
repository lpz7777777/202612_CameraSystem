# Studio Link · Windows USB 传输

本目录只处理相机识别、连接、固定协议收发与错误报告。[相机端命令](../../firmware/link/ptp/studio_link_io.inc)和[授权状态](../../firmware/link/ptp/studio_link.inc)决定哪些操作可以执行。协议不提供任意路径、内存、远程执行、拍照或 ROM 操作。安装和回退由上层完成。

## 先检查连接

用支持数据传输的 Mini USB 线，退出 EOS Utility、照片导入和其他占用相机的程序。先在机身按需启用 Studio USB，再连接电脑。在 Windows 终端切到 `studio-link` 目录运行下面的命令。第一条列出 WPD 端点，第二条另查 WIA，均不会打开相机。

~~~powershell
python -B -X utf8 -m transport --backend wpd
python -B -X utf8 -m transport --backend wia
~~~

默认 WPD。若没有设备，或驱动明确拒绝厂商命令，关闭原会话后手动尝试 WIA。两个列表中的设备可能是同一台相机，不要同时打开。无需安装第三方 Python 包、USB 过滤器或更换驱动。驱动不兼容时，保留读卡器作为恢复途径。

返回 JSON 的 `devices` 数组里包含 `id`、`name`、`manufacturer`、`description`。只列出 [EOS 700D 的 USB 04A9:3272](https://github.com/gphoto/libgphoto2/blob/master/camlibs/ptp2/library.c#L2259)。未识别硬件 ID 的设备不会仅凭名称打开。列表为空并不说明 SD 卡或相机损坏。`id` 可能含序列号，公开日志前请打码。

## 开发接口

以下代码只在恰好一台兼容设备时读取状态。返回 `0x2001` 仍需检查应用标识、构建和权限。

~~~python
import json
from transport import WpdDevice, WpdError, enumerate_devices

rows = enumerate_devices(timeout=8, backend="wpd")
if len(rows) != 1:
    raise WpdError("请检查设备列表并显式选择目标相机")
with WpdDevice(rows[0]["id"], timeout=15) as camera:
    rc, params, data = camera.exchange([1, 0, 0, 0, 0], phase="read")
    if rc != 0x2001:
        raise WpdError(f"PTP 0x{rc:04X}")
    status = json.loads(data)
    if status.get("magic") != "SLK1":
        raise WpdError("版本或协议不匹配")
    print(status["build"], status["write"])
~~~

- `WpdDevice` 接受枚举返回的原 ID。前缀 `wia:` 明确选择 WIA。单会话内可持续调用，操作串行，退出 `with` 自动释放。
- 每次请求只允许操作码 `0x9997` 与 5 个无符号 32 位参数。子命令 1 读状态，2 查询文件，3 读块，4 上传块，5 清空未提交的专用缓存。1 至 3 用 `phase="read"`，4 用 `phase="write", data=bytes`，5 用 `phase="none"`。每个数据块最多 16,384 字节，上传包最多 4 MiB。
- PTP 响应码和参数作为结果返回。WIA 结构没有响应参数个数字段，固定返回五项。WPD 返回驱动报告的实际项数。当前固件不要求响应参数。USB 断开、超时、格式错误和驱动错误抛出 `WpdError`。
- 每次会话在独立 Python 进程内初始化 COM，超时会丢弃该会话。计时针对单次设备调用，包含本次管道传输。进程退出不能撤销已经到达相机的字节。写入异常后不要立即重发，应重新连接核对状态、已接收长度和机内许可。程序不会重复发送 PTP 事务，不自动切换后端。
- `0x2005` 可能是固件未实现命令。`0x200F` 为相机拒绝访问，检查机身授权与时限。`0x2019` 为忙，先等拍照或显影完成。`0x201D` 为参数无效。Windows `0x80004001` 或 `0x80070032` 表示驱动可能不支持该扩展。`0x80070005`、`0x80070020` 先检查权限和设备占用。

## 实现核对

[微软 WPD 说明](https://learn.microsoft.com/en-us/windows/win32/wpd_sdk/supporting-mtp-extensions)指出相应命令依赖 WPD MTP 类驱动。[_wpd.py](_wpd.py) 用 [IPortableDevice::SendCommand](https://learn.microsoft.com/en-us/windows/win32/api/portabledeviceapi/nf-portabledeviceapi-iportabledevice-sendcommand) 分别检查 COM 返回值、驱动的 WPD_PROPERTY_COMMON_HRESULT，以及最终 PTP 响应码。使用 [Windows SDK 的命令和属性 ID](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/WpdMtpExtensions.h)，数值参数置于 PROPVARIANT 集合，长度为 64 位总量，读取或写入各块后以 [END_DATA_TRANSFER](https://learn.microsoft.com/en-us/windows/win32/wpd_sdk/wpd-command-mtp-ext-end-data-transfer) 结束。[_wire.py](_wire.py) 对短读、已确认写入长度、未知总长和上限做检查。

[_wia.py](_wia.py) 通过 [IWiaItemExtras::Escape](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/vendor-extended-commands) 发送厂商请求。按 WDK 的单字节对齐，[请求](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ptpusd/ns-ptpusd-_ptp_vendor_data_in)固定头部 38 字节，[响应](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ptpusd/ns-ptpusd-_ptp_vendor_data_out)固定头部 30 字节。会话号与事务号由驱动负责。程序不发清除端点、设备重置或增删照片对象的命令。

## 离线复测

~~~powershell
python -B -X utf8 -m unittest transport.test_transport -v
~~~

[19 项测试](test_transport.py)覆盖本机原生 COM 属性、WPD 收发、驱动返回不支持、WIA 打包和异常长度、部分写、连接中断、持续会话及隔离超时。发送与响应使用内存中的替身，不打开硬件。

[本机 700D 的 USB 记录](../../private/organization/link-tests/README.md)显示两种接口都能转交 0x9997 读取命令。WPD 还完成了分块上传、已确认块之后的会话重开、前缀比对与清空私有暂存包。未测试正在写入时物理拔线，WIA 只测过读取。
