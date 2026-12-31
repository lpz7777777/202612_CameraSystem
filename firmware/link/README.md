# Studio Link · S29.2 机身端

[用户操作](../../docs/studio-s29b.md) · [Windows 程序](../../studio-link/README.md) · [交付记录](../../private/organization/link-tests/README.md) · [发布清单](release.sha256)

本机已完成 WPD 与 WIA 读取、WPD 传输及编号 1018 说明文件的安装和恢复。[实机留档校验](../../private/organization/link-tests/field_check.py)只读取电脑上的证据。[回放测试](tests/roundtrip.py)用 POSIX 临时目录编译并执行机身更新器，包含私有暂存、说明文件恢复、拒绝错误包等情况。真实启动程序的升级仍待测试。

本次基于 S29.1。长期功能按职责放在 firmware/link，版本代号 s29b。S29.1 的显影内核、色彩表、回放退让和 CR2 布局沿用。在本机的 Magic Lantern ed3e7c0df 源树中，platform/700D.115/stubs.S 已有 ptp_register_handler，而 platform/Makefile 原本关闭了 CONFIG_PTP、CONFIG_PTP_CHDK 和 CONFIG_PTP_ML。上游通用调试接口包含超出本工程需要的内存及文件操作。因此只注册 Studio 需要的一个操作，保留默认调试接口的关闭状态。

## 代码位置

| 入口 | 内容 |
|---|---|
| [build_link.sh](../../tools/build_link.sh) · [apply.py](apply.py) | 复用上游归档、S28、S29.1 增量以及上游 LZMA 的 SHA-256 实现。改动只注入临时构建树。 |
| [studio_link.inc](ptp/studio_link.inc) · [studio_link_io.inc](ptp/studio_link_io.inc) | 机身按键授权、状态、限时传输。读端与安装线程互斥。 |
| [studio_update.inc](update/studio_update.inc) | 分块收件、核对版本、拆包、二次确认、保留原件和出错回退。 |
| [files.json](files.json) | 可维护文件的唯一编号表。电脑和固件共用，主机不能上传路径。 |
| [bank.py](bank.py) | 校验十卷并生成与其一致的待办校验表。 |
| [roundtrip.py](tests/roundtrip.py) · [host.c](tests/host.c) | 电脑协议调用实际更新器，验证故障注入、旧版及新版本文件。 |
| [boot.py](ptp/boot.py) · [loop.py](ptp/loop.py) | 相机菜单和模拟传输。隔离测试树只用于本机仿真。 |

## 固定协议 v1

操作号 `0x9997` 是本工程的试用值。五个小端 32 位参数分别是子命令、编号或总长度、偏移、块长、本次授权值。任意方向每次最多 16 KiB。锁定时只返回版本与关闭状态。读取、上传分别依赖实体 SET 授权，开机默认 OFF，10 分钟后失效。授权值用于拒绝过期请求，不提供密码学身份认证。

| 子命令 | 方向 | 用途 |
|---|---|---|
| 1 | 读 | 余下参数全 0，返回 SLK1 状态 JSON。电量来自原生档位，阶段耗时按毫秒报告。 |
| 2 | 读 | 以固定编号取 exists 和 size。 |
| 3 | 读 | 按偏移读取指定长度。编号 1～8 为 S28 日志段，100～199 为 CRASH，200～299 为 JP，1019 仅回读暂存包。 |
| 4 | 写 | 只顺序写 B:/ML/LINK/INBOX.PKG，最多 4 MiB。 |
| 5 | 无数据 | 清理旧的私有上传槽，不清照片、队列、模块或回退目录。 |

包头为 SLU1、机型值 700115、总字节、记录数。每条 76 字节，依次为 ID、新旧长度、新旧 SHA-256。按 ID 降序排列，接数据与整体 SHA-256。安装前比对旧文件、整体摘要、余量、待办与电量。先验证全部新文件并回读，再移动至指定目标。配对符号表和启动文件最后切换。每次尝试单独建立 ML/LINK/Uxxxxxxx，O 加四位 ID 是旧文件，N 加四位 ID 是未提交文件。安装行为要求第一次 SET 检查，30 秒内第二次 SET 确认核对码。电脑不能直接重启或安装。摘要用于核对传输完整性，包未做发布者签名。卡上多次改名存在断电窗口，保留读卡器作为恢复路径。

## 构建与复核

在 WSL 工程根运行。单独开发时使用新输出目录，保持历史产物原样。代码更新后应针对新构建重新做仿真。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s29b "$PWD/build/dev-link"
python3 -Bu emulation/run.py --build s29b --test
python3 -Bu firmware/link/tests/roundtrip.py
python3 -Bu firmware/link/verify.py
~~~

后面三个命令针对正式 s29b 树和已存证据。`build/dev-link` 使用同级 `build/dev-link.sha256`，可在电脑端选作差异比较的输入。普通构建默认核验当前 JSTREAM 与 S28 完全一致，新的内核实验需要独立测试及同步更新其版本校验。
