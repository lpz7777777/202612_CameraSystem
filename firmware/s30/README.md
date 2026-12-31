# S30 / S30.1 / S30.2 · EOS 700D 1.1.5

[用户指南](../../docs/studio-s30.md) · [S30 发布清单](release.sha256) · [S30.1 发布清单](remote/release.sha256) · [S30.2 发布清单](recover/release.sha256) · [USB 文件协议](../link/README.md) · [PC 端](../../studio-link/README.md)

版本沿用 S28 应用层、S29.1 暂停恢复、S29.2 文件维护。每次从干净源码树组装。[构建脚本](../../tools/build_link.sh) 输出到各自版本目录，额外指定目标可做独立复建。编译过程不连接相机。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s30
bash tools/build.sh s30a
bash tools/build.sh s30b
python3 -B emulation/run.py --build s30b --test
python3 -B firmware/s30/recover/virtual.py boot
python3 -B firmware/s30/recover/virtual.py loop
python3 -B firmware/s30/recover/virtual.py panel
python3 -B firmware/s30/recover/virtual.py photo play
python3 -B firmware/s30/recover/virtual.py photo cr2
python3 -B firmware/s30/tests/qemu.py remote-loop
python3 -B firmware/s30/tests/qemu.py remote-photo play
python3 -B firmware/s30/tests/qemu.py remote-photo cr2
python3 -B firmware/s30/remote/tests/boot.py
python3 -B firmware/s30/remote/test_camera.py
~~~

## 文件职责

| 入口 | 职责和证据 |
|---|---|
| [apply.py](apply.py) · [remember.inc](remember.inc) | 移动 2,432 字节 Studio 运行表，恢复当前配置的长期选择。配置只存模式，启动重新建立会话状态。令牌用于检查授权是否改变，不提供主机身份认证。[235 个请求](tests/lease/README.md) |
| [pages.inc](pages.inc) | 自动档优先单块双页，再用两块固定页，64 KiB 不足时增加 56 KiB 档。分配或取消后归还已取得的页。[分页与故障](tests/pages/README.md) |
| [io](io/README.md) | CR2 扩页、释放缓存的条件、失败回退、交互及慢卡收缩、跨页校验与 20 张重放 |
| [accel](accel/README.md) | ARMv5TE JPEG 正向变换和量化，27 张成片逐字节回归 |
| [remote/apply.py](remote/apply.py) · [console.inc](remote/console.inc) | S30.1 新增命令和本次开机许可，读取原机状态，按序接收一次操作 |
| [worker.inc](remote/worker.inc) · [surface.inc](remote/surface.inc) | 菜单任务执行受限操作，按需冻结帧。最多占 6 × 57,600 B 加单个 16 KiB 传输包。仅用普通固定堆，申请不足则本次失败。约 8 秒后释放 |
| [screen/panel.inc](remote/screen/panel.inc) | 读取 LCD 前屏索引层和基础调色板，检测传输块内页面翻转。前屏跨块可能变化。画面控制台区分前屏和机身离屏帧 |
| [安全与内存测试](remote/check/README.md) | 过期、撤销、命令重放、快门拒绝、分配中断与画布测试 |
| [内核与硬件研究](../../research/s30/README.md) | 仅在电脑使用留档图片和本机 700D 源码进行验证 |

## S30.2 恢复与拒绝诊断

[恢复实现](recover/apply.py)只在机身主动检查、接收计数均为零且未进入安装时重新校验。完整校验通过后才能重建计数，安装仍需要机身核对和第二次 SET。状态 io 对应最近一次接收拒绝的原因。参见[边界测试](recover/tests/README.md)及[实机记录](../../private/organization/s30b-tests/README.md)。本次读卡器升级没有执行旧版 transition.py 的上传流程。

## S30.1 扩展

0x9997 仍只接受固定操作。命令 1 的状态新增 lab、lab_seq、lab_result、lab_frame、gui、dialog、screen、locked、menu、playback、file。旧 play 是回放让出计数。长期选择以 persistent=1 且当前已授权识别，ttl=0 单独出现不能判断长期。离线时不接收任何控制。

命令 6 只传索引画面或固定色板。item=0 为前屏，1 为完整色板，2 以上必须精确等于当前离屏帧号。命令 7 按序号接收限定动作。1 为仪表，2 为快捷，3～6 为左、右、上、下，7 为魔灯顶层，8 为拍照待机请求 PLAY，9 为一次非 B 门单张拍摄。动作序号用于去重。lab_result 为 1 表示排队，2 表示绘制或派发，3 表示拒绝，4 表示画面失败。实际动作另核对 menu、playback、file。没有任意按键、任意访问、电脑安装或自动重发接口。

[升级工具](tests/transition.py) 默认只在电脑比对发布清单。S29.2 到 S30 使用默认目标，S30 到 S30.1 加 --remote。stage 先检查 87 项本地清单及变更范围，37 项卡上文件与电脑版完整一致且没有旧暂存时才上传。verify 只读。finish 需要重启后授权有效，核对 37 项和原包全文后才清本次暂存。保留旧版备份。回退用[操作指南](../../docs/studio-s30.md)。

## 单张日志

jp30 的字段顺序为布局、回退掩码、堆余量 KiB、最大连续块 KiB、读次数、写次数、复核次数、放弃行数、重做前已花的工作毫秒数。布局 1/2/3 对应连续、分开、临时。回退掩码各位对应单页空间不足、连续分配失败、双页连续空间不足、输入页失败、输出页未取得。cr30 见 [CR2 说明](io/README.md)。两组同时存在才按新版解析。日志按字段分组，无法仅凭 S28.LOG 的文件名判断版本。S30、S30.1、S30.2 的显影内核相同。
