# Studio Link 机身通信 · 700D 1.1.5

[相机授权与状态](studio_link.inc) · [PTP 分发与读文件](studio_link_io.inc) · [发布文件表](../files.json) · [安装事务](../update/studio_update.inc) · [本机验证](../../../private/organization/link-tests/ptp/README.md)

## 机身操作

1. 打开相机，切到拍照模式，关闭实时取景与回放。先等显影队列清空。
2. 按垃圾桶打开魔灯，选「调试」页的「USB 联机」。新配置下从快捷页向左三次，到调试后向下三次。以菜单名称为准。
3. 第一次按 SET 开放读取，再按一次允许上传，第三次关闭。只用可信电脑和数据线。确认选项后退出菜单再接线。初次连机先试读取。
4. 每次授权最长 10 分钟。电脑轮询不会延期，退出菜单后授权仍有效，重启自动关闭。拔线本身不撤销授权。工作完成请主动关闭。
5. 更新时，在电脑完成传输和回读校验后退出连接，回相机「调试 → USB 更新」。第一次 SET 复核文件，对照电脑显示的 12 位十六进制校验码，确认相同后再按 SET。未核对时不要继续。等待「重启」再正常关机。不要在安装时触碰其他按键或断电。留好读卡器与电脑备份。

权限开关只响应本机菜单的 SET 路径。机身界面打开后无需长时间保持在 USB 页。不可将设置状态、菜单中的读取选项或仿真注册成功当成 Windows 已连通的证据。实机 USB 下机身菜单能否正常操作尚待验证，优先先授权再连接，完成传输后再退出电脑连接。

## 通信约定

适配本项目的 [Magic Lantern 700D.115 平台定义](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/platform/700D.115/stubs.S)和 [PTP 回调接口](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/src/ptp.h)。上游 [通用收发代码](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/src/ptp.c) 的接收分支没有核对每次传输结果。本实现对每次请求的长度、处理结果、文件状态分别检查，接收后再次核对许可。尚需在真机确认接收回调成功时返回 0 的约定。

固定操作号 `0x9997`，五个 32 位无符号参数，顺序为操作、文件号或总长、偏移、长度、授权标记。所有保留字段送 0。每个请求一次数据阶段，最多 16 KiB。无任意路径、文件枚举、下载照片、脚本执行、寄存器访问或远程安装命令。未启用上游 ML、CHDK 调试接口。

| 操作 | 数据方向 | 第二至第五参数 | 约定 |
|---|---|---|---|
| 1 | 机身到电脑 | 全 0 | ASCII JSON，锁定时仅答 magic、build、token=0、write=0 |
| 2 | 机身到电脑 | 文件号、0、0、token | JSON 中 size 为字节数，exists 为文件大小查询是否成功 |
| 3 | 机身到电脑 | 文件号、偏移、长度、token | 文件片段，每片独立打开、读取、关闭并核对长度 |
| 4 | 电脑到机身 | 包总字节、偏移、长度、token | 仅转交安装器的固定暂存文件，最多 4 MiB |
| 5 | 无 | 0、0、0、token | 清理尚未提交的暂存包，要求上传权限 |

文件号 1～8 对应 S28.LOG 与 A～G 分段。100～199 对应 CRASH00.LOG 到 CRASH99.LOG，200～299 对应 JP000000.BIN 到 JP000099.BIN。1000～1063 中仅允许 [files.json](../files.json) 列出的文件以及 1019 的暂存包回读。无权访问其他路径。只有明确授权上传才可写入 `ML/LINK/INBOX.PKG`，正式文件由本机安装器在另一次人工操作后处理。

状态信息中的 `battery` 是原厂电池档位，700D 此构建没有可信的电量百分比。`queued` 为等待队列长度，不含当前张。`state`、`progress`、`cr2`、`paused`、`error`、`film` 反映画面和队列状态。`dec_ms`、`lut_ms`、`enc_ms` 取自和显影监测页相同的累计计时器，单位毫秒。`received` 是当前启动以来最近一次暂存的字节计数。`busy` 只表示基础文件操作门禁，写入还需满足电量、空间和更新器状态等要求。`ttl` 为本次授权剩余秒数。`token` 仅用于识别权限变更，不提供密码学身份认证；确认电脑可信后才可开启。

关闭、过期、拍摄切换、卡不符、显影、半按、间隔、清洁、取景、回放和拍摄结束后 3.5 秒保护窗都会拦截文件操作。状态轮询可在显影中使用，内存紧张时会拒绝请求。无常驻数据缓冲，临时缓冲只来自普通非拍摄堆的 DMA 分配。互斥锁仅用于协调单次请求和安装器，获取失败立即退出。正在处理的包块不会被另一个请求接管。

## 复测方法

先按主流程生成 S29.2 及对应本地 ELF，进入 WSL 工程根目录。下列测试均不打开物理卡或真实 USB 设备。

~~~bash
source ~/ml700d-work/env.sh
d=private/organization/link-tests/ptp
mkdir -p "$d"
src=$(cat ~/ml700d-work/s29b.path)
gcc -std=c11 -Wall -Wextra -Wno-unused-parameter -Werror -O2 -fsanitize=address,undefined -fno-omit-frame-pointer -no-pie -idirafter "$src/src" firmware/link/ptp/check.c -o "$d/check"
"$d/check"
python3 -Bu firmware/link/ptp/boot.py
python3 -Bu firmware/link/ptp/loop.py
~~~

[check.c](check.c) 使用上游头文件与实际 PTP 处理函数，替换机身 API、FIO、更新器和收发。 [boot.py](boot.py) 使用发布包模拟两次开机，核对注册调用与菜单权限。 [loop.py](loop.py) 在自动清理的临时树中加入 [camera_test.h](camera_test.h) 模拟数据收发，复用本机构建内的真实 ARM 处理器和安装器。它通过按键开放权限并分块读写虚拟卡，最后安装正式包中的启动文件、符号表、随卡说明，重启同一虚拟卡并检查原件备份。测试夹具不会放到发布包里。用这三道检查可以分别发现协议逻辑、机身集成与文件操作问题。只有外接真实数据线才能验证 WPD、实际 PTP 传输和物理断线时的表现。
