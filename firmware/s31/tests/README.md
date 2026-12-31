# S31 · EOS 700D 整机回归

本目录的测试只使用 QEMU 内的临时虚拟相机和虚拟 SD。脚本不枚举 USB 设备，不操作读卡器和实机，不向佳能 SDK 发送拍摄请求。退出测试后只留本地日志、少量界面截图和文件校验值。

开始前需要 S30.2 与 S31 两套构建及各自同一轮编译的 ARM ELF。先用 [构建脚本](../../../tools/build.sh) 完成准备，测试启动后不要覆盖构建目录或工作树标记。WSL 下在工程根目录执行下列命令。使用 Python 原有断言，不能加 -O。

~~~bash
source ~/ml700d-work/env.sh
python3 -Bu firmware/s31/tests/virtual.py boot
python3 -Bu firmware/s31/tests/virtual.py upgrade
python3 -Bu firmware/s31/tests/virtual.py handoff
python3 -Bu firmware/s31/tests/virtual.py panel
python3 -Bu firmware/s31/tests/virtual.py loop
python3 -Bu firmware/s31/tests/virtual.py photo play cr2 shelf
~~~

也可以用 [suite.py](suite.py) 一次并行运行上述八项。执行 `python3 -Bu firmware/s31/tests/suite.py --jobs 4`，可选 `--extra` 会再增加五个中断场景。同一构建只运行一个套件。目录 suite 下按启动文件摘要前 12 位区分结果，summary.json 记录各项退出码和主机端总耗时。

## 证据范围

| 用例 | 取证方法 | 成功标准 |
|---|---|---|
| boot | [原始发布版本](body.py)在同一张虚拟卡上连续四次开机。读取 ELF 对应计数和每次关机保存的配置。 | 临时 Upload、关闭、Read 均不能开启长期拍摄。Shot x1 只在本次开机有效。Test+ 要求 Upload+、机身 SET 并跨重启保留。第 4、6、7、8 行均可撤销。开机未自动触发命令，快门任务、照片和待办队列均无新增。 |
| upgrade | 采用未修改的 S30.2 和 S31。先在 S30.2 上选 Upload+，关机后在临时虚拟卡放入完整包，模拟接收计数丢失。 | 首次 SET 核验后恢复长度，摘要与电脑准备的包一致。再次 SET 安装，重启后 87 个发布文件和所有被换出的原文件逐字节验证。原 Upload+ 保留，拍照许可默认关闭。 |
| handoff | 只在一次性 ARM 编译树加入[模拟 PTP 回调](handoff.inc)。菜单打开以及模拟相机屏幕点亮、未锁键两种状态均不满足真正的佳能联机单拍条件。 | Panel 与未开调试不能委托。Shot x1 首次有效请求后降为 Panel。Test+ 两次委托检查均保留长期许可。机内执行结果明确拒绝，不把 PTP 收包成功误记为授权。序号错误、重复发送、Test+ 直接请求机内快门均被拒，未生成照片。 |
| panel | 一次性 ARM 回调，使用 [S30 机内绘图与读屏流程](../../s30/remote/test_camera.py)。 | 5 张相机生成的 720 × 480 离屏帧共 110 块，状态报告 S31、新字段完整。Panel 不允许实际按快门。 |
| loop | 在一次性 S30.2 源码副本里编译[模拟 USB 数据阶段](../../link/ptp/loop.py)，通过原本的 ARM 更新流程安装 S31。 | 上传包回读一致，机身安装成功，原件备份和目标替换无缺项。重新启动未获得调试或拍照许可。 |
| photo play、cr2、shelf | 复用[历史照片回归](../../s29a/pause/play.py)，只读 3172 原件和既往成片，在临时影像中运行未修改的 S31。 | 分别在 JPEG 和 CR2 阶段进入回放、在 CR2 阶段打开胶卷展架并切换列表。结果必须与既往成片完整字节一致，备份等同原件，无待处理票据和临时残留。记录是否实际借用图形缓存。 |

所有涉及数据修改的场景都在临时虚拟 SD 内执行。代码保留额外的 photo repeat、halt、cancel、jpg、raw 回归入口。最后两项只修改临时虚拟卡中对应副本的一个中点字节，用于验证异常时不发布。

## 读结果时注意

- [实测记录目录](../../../private/organization/s31-tests/)中，boot 和 upgrade 以启动文件摘要前 12 位分目录。handoff、transport 和 ptp 资料以 loop- 和前 8 位分目录，pause 下各场景的 JSON 含完整启动文件摘要。
- loop、panel、handoff 均会构建模拟接口。它们在日志里输出的包摘要**严禁用于机身实际安装核码**。真实更新时只按本次电脑端完整上传、回读并核对的代码操作。
- 接口模拟只检验是否正确允许或拒绝请求，不能替代实机单拍、对焦、锁键、显影耗时、供电或真实传输压力测试。启动测试中的 QEMU 键盘模拟机身按键，虚拟机内没有 Windows 佳能连接。

## 本次发布记录

S31 启动文件的 SHA-256 为 1d9b45ec81b702f31a30a05e75e37a8f59cff326d7dc0c1e20334cd8a01dbe35。[常规八项](../../../private/organization/s31-tests/suite/1d9b45ec81b7/summary.json)和另行运行的五项附加测试全部通过。[照片场景校验记录](../../../private/organization/s31-tests/suite/1d9b45ec81b7/photo-cases.json)覆盖两组中共八项照片回归。

- [四次开机](../../../private/organization/s31-tests/boot/1d9b45ec81b7/states.json)采集 40 组状态。四次关机保存的 remember/capture 依次为 2/0、2/1、0/0、0/0。Test+ 启用后第三次开机恢复，撤销后第四次保持关闭。
- [未插桩安装](../../../private/organization/s31-tests/upgrade/1d9b45ec81b7/states.json)从 S30.2 换入五项，差异包为 1,012,792 字节。87 项发布文件与五份旧件备份均正确。机身升级后不会自行打开长期拍摄。
- [单拍委托](../../../private/organization/s31-tests/handoff/loop-1d9b45ec/stages.json)验证不符合佳能连接条件时的三次安全拒绝。未调用佳能快门。
- [展架切换](../../../private/organization/s31-tests/pause/shelf.json)记录 CR2 进度 1% 时图形余量由预读占用，进度 8% 时已退还。胶卷、列表和返回胶卷的显示均符合预期。五个成功显影场景初始页数为 4 或 5，最终均回落至 2 页。每个场景的完整 JPG 与 CR2 均与历史 3172 成片逐字节相同，旧件备份均与来源一致。
- 余下三个场景覆盖取消和原件变化。主动取消时保留源文件，JPG 或 CR2 单字节发生变化时拒绝继续发布并保留核对票据。
