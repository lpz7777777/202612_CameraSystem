# S3 与 S6 至 S8 胶片主机测试

S7 和 S8 沿用 S6 的胶片引擎，测试这两版时也使用 `--version s6`。仪表和菜单切换请另用[整机仿真](../../emulation/README.md)检查。

在 Windows 项目根目录打开 PowerShell，使用已有的 WSL Ubuntu、Python 3 和主机 GCC。

```powershell
wsl.exe python3 tools/film_test/run.py
wsl.exe python3 tools/film_test/run.py --sanitize
wsl.exe python3 tools/film_test/run.py --version s6
wsl.exe python3 tools/film_test/run.py --version s6 --sanitize
```

前两条检查原有 S3 行为。后两条改用 [S6 胶片引擎](../../firmware/s6/src/film.inc)和 [S6 实时取景控制](../../firmware/s6/src/film_lv.inc)，共用 S3 的配方与编号。在 Linux 或 WSL 终端内运行时去掉 `wsl.exe`。`--sanitize` 额外启用 AddressSanitizer 和 UndefinedBehaviorSanitizer，需要 GCC 对应的运行库。每轮正常结束会打印多行 `PASS` 并返回 0。断言失败会中止并返回非零值。

[run.py](run.py) 校验项目内的 `vendor/magiclantern-ed3e7c0df.tar.gz`，从归档中取出菜单定义、700D.115 按键码、照片风格转换及选择回调和两轴白平衡设置函数，在临时目录编译 [test_film.c](test_film.c)。测试直接包含当前 [film.inc](../../firmware/s3/src/film.inc)、[film_lv.inc](../../firmware/s3/src/film_lv.inc) 和 [film_stock.inc](../../firmware/s3/src/film_stock.inc)。无需联网、相机 ROM、存储卡、模拟器和 ARM 工具链。测试结束后临时文件自动清理。

## 覆盖范围

- 从十个照片风格槽及蓝／琥珀、绿／洋红各 19 个初值的全部 3,610 种组合出发，依次切换十款胶片。每次切换模拟配置重载，最后核对恢复值。
- 检查旧 S2 记录能否恢复原风格、是否被错认成同编号的 S3 配方。
- 检查打开菜单时零写入，缺少参数、机型或固件不符、无效备份、申请任务失败、非拍照模式、清洁传感器及半按快门时的保护逻辑。
- 模拟按住 SET 转拨轮、首个 SET 抬起、按键弹跳、连续转动、一次收到多格、立即确认、计时器回绕。检查普通曝光拨轮、放大、快门和退出实时取景的放行结果。
- 检查 MENU、删除键、半按、放大、退出实时取景和 30 秒无操作时的取消与恢复。检查录像、关机、请求丢失和 350 毫秒延迟回读期间的行为。
- S6 增加 Av 档的短按和长按 SET、过期的长按定时器、上下键切片、回放键进入预览和透明菜单的延迟、拒绝与超时。单独长按 SET 后不换卷应保持三个相机参数不变。关闭 SET 快捷键后仍可从胶片菜单按 PLAY 预览。
- SET 快捷预览在 30 秒无操作后取消。S6 的 PLAY 入口保持选片状态直到确认、取消或相机退出可用的取景状态。

## 如何解读结果

测试以可控时序模拟相机属性通知、配置保存、任务调度和透明菜单状态。它可以发现一次改变尚未回读就提前确认、预览取消后留下错误参数、旧备份与新配方混淆等问题。实际按键分发、不同任务间的抢占、机身写卡和重启、屏幕刷新以及成片色彩仍需在模拟器或真机上分别确认。尤其应在真机 Av 档核对选片条出现后拨轮是否仍然改变光圈，主机测试无法验证机身是否转发物理拨轮事件。
