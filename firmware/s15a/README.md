# Studio S15a · EOS 700D 1.1.5 回放修正

[操作与日志](../../docs/film-s15.md) · [S15 基线](../s15/README.md) · [发布包](../../build/700D.115-s15a/) · [S15 回退包](../../private/rollback/restore-S15-20261221/)

## 故障和修正

[3089 实机日志](../../private/backups/before-s15a-20261221-034821/ML/FILM/S15.LOG)显示 Gold 200 成功，E00、pv=1，耗时 64.903 秒。[进阶 JPEG](../../private/camera/s15-new/DCIM/100CANON/IMG_3089.JPG)完整可读。旧卡没有 VIEW.LOG，无法确定当时是哪一次显示状态变化触发了退出。

旧版在取得回放画面后，只要某次检查发现屏幕、前台或 PLAY 状态暂时无效，就可能结束循环并主动要求佳能回待机。未完成首帧且没有显式错误时，旧版也跳过了记录。

- [按键和仪表](play.patch)让首次真实 PLAY 交给佳能一次，同时唤醒查看器。首帧前或最初 250 毫秒的重复 PLAY 信号不会触发切换。MENU 或半按可退出，出现成片后再按 PLAY 交还佳能。显影时仍走原生回放。
- [查看器](viewer.inc)将只读解码与画面状态分开。短暂丢失前台时等待状态稳定，重取并重画。原生回放意外退回拍摄待机时，只在核实内屏和待机对话框后尝试位图层，暂停仪表重绘。位图颜色为近似效果。未知页上不交换 YUV 数据。
- 不更改 LUT、显影、基础图备份或 CR2。正式版只索引本次开机新完成的自动成片，更新后请重新拍摄测试。原来的 3089 不会被重算。
- VIEW.LOG 沿用有大小上限的安全写入，退出时尽力追加。关机、拍摄等不安全状态可跳过。`stage` 的 1–6 依次是准备、等待屏幕、内存、读取、绘制、已显示。`open` 为首次提交耗时毫秒，0 代表没有显示。`exit` 的 1 是 MENU 或半按，2 是切回原生。`repair` 统计恢复，`idle` 表示待机位图路径，`repeat` 是滤掉的重复 PLAY 数。显影日志仍写 S15.LOG。

## 仿真验证

- 对旧版注入[重复 PLAY](../../private/emulation/s15-play-eyv8b14n/observations.json)、[短暂关屏](../../private/emulation/s15-play-6wokevln/observations.json)、[PLAY 状态丢失](../../private/emulation/s15-play-r1gzufv5/observations.json)、[前台丢失](../../private/emulation/s15-play-q6b7p31l/observations.json)和[佳能回待机](../../private/emulation/s15-play-j8s07dp9/observations.json)都能触发异常退出。新版通过[前四项组合](../../private/organization/s15a-tests/play1.log)和[回待机](../../private/organization/s15a-tests/idle1.log)，复核画面内容、MENU 退出、再次打开与原生回放。
- [3089 自动显影测试](../../private/organization/s15a-tests/realA.log)使用相机基础 JPEG 和配对 CR2。重新生成的 9,184,672 字节 JPEG 和缓存均与实机逐字节一致，CR2 未变，首次 PLAY 命中缓存。
- [Av 档测试](../../private/organization/s15a-tests/indexed.log)使用本机设置和开机已存在的 3089 配对图，在临时构建内模拟一条成功显影记录。三次均稳定显示，首次提交分别为 230、223、216 毫秒。仅为仿真用时。真实显示时序仍需机身确认。
- [模拟 YUV 页](../../private/organization/s15a-tests/viewA.log)和[碎片化内存](../../private/organization/s15a-tests/fragA.log)覆盖翻片、删除拦截、校验错误与整图解码。预览与解码像素一致。另见[正式包整机测试](../../private/organization/s15a-tests/reg1.log)和[原设置 Av 档测试](../../private/organization/s15a-tests/avSaved.log)。

在 WSL 项目根目录复测。故障注入与模拟快门均只存在于临时副本。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s15a
export STUDIO_S15_RELEASE=s15a
python3 -B emulation/s15_play_stability.py
python3 -B emulation/s15_play_stability.py --only idle
python3 -B emulation/s15_view_test.py
python3 -B emulation/s15_view_test.py --fragmented
python3 -B private/organization/s15_real_diagnose.py --number 3089
python3 -B private/organization/s15a_indexed_play.py
python3 -B emulation/run.py --build s15a --test
python3 -B emulation/s6_av.py --build s15a --saved
~~~

发布包 autoexec.bin 的 SHA-256 为 `7b24f3c658cec225c6b77cb65476829546ca4a28cb1423922e3c644390fc2f4a`。[21 个更新文件](../../private/backups/before-s15a-20261221-034821-verified.json)和 [DCIM 218 个文件](../../private/organization/history/s15a/s15a-dcim-verified.json)已回读核对。
