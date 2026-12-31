# Studio S19 · EOS 700D 1.1.5 取景调度

[机身操作](../../docs/film-s19.md) · [本地日志](../../private/organization/s19-tests/) · [S18 原生回放](../s18/README.md)

## 卡顿来源和处理

S18 默认给装卷后的 1× 取景做全时软件预览。每帧需转换 172,800 组 UYVY 像素对，处理 691,200 字节的输入和同样多的输出。屏幕可能多次显示同一输出页。42 ms 启动间隔并不代表实机能达到 24 fps。旧卡配置未覆盖该默认值。对焦、光照和曝光对实机帧率的影响无法从现有日志推算。

[S19 调度](../../tools/s19_live.py) 继承 S18，保持相同的 JPEG 编解码模块、显影算法、拍摄设置、原生 PLAY 与十卷取景表。显影日志改为 S19.LOG。未编入任何 CR2 写入或机身刷写代码。

- 沿用 `studio.film.color`。0 用原生，1 在选卷条打开时增强，2 持续增强。曾明确关闭的配置仍关闭。未配置或原来设为 1 的用户现在默认仅选卷。
- 提交和显示同步都检查选卷状态。确认、取消或切换到尚未生效的配方时让出显示。正常构图在没有在用画布时直接返回。继续沿用 240 ms 延迟释放，防止显示引擎仍在读这块内存。
- [像素转换](row.h) 将色度限幅改为查表，纯灰阶走单独分支。单帧超过 60 ms 后每两行算一行，直接向两行写入同一结果，省掉从显示页重新读回的复制。低于 22 ms 恢复逐行。仅作用于取景，不能推断拍后显影提速。

## 验证

- [菜单](../../private/organization/s19-tests/preferences.log)用未加测试钩子的构建，操作偏好设置并重启，1 → 2 → 0 → 1 读回正确。
- [默认模式](../../private/organization/s19-tests/lv-regular.log)逐卷比较完整输出。SET、MENU 和重新进入后，取景任务继续运行，处理帧数保持不变，输出页归还。原生、持续、强制双行、内存不足和表损坏合计六种模式通过。使用仿真输入与独立同步标记，无法还原实机屏幕时序。
- [主机测试](check_rows.c)比对十卷与 256 个增益极值组合，在单行、双行下与旧算法参考行一致。测试含内存边界检查。
- 通过菜单和语言、Av 和拨轮、四向弹窗、运行监测、四张队列测试。3089 基础图复算与参考成片逐字节相同。原生回放能进入，空卡可退出。有历史实图时仍无法在仿真器确认退出，见 [S18 对照](../s18/README.md)。
- [CR2](../../docs/research-cr2-s19.md) 的两种候选放在虚拟卡中独立研究。实机发布包不包含这两个试验。

## WSL 复测

从项目根目录执行，所有仿真卡均为临时副本。最后一项依赖已保存的私人实拍对照。

```bash
source ~/ml700d-work/env.sh
bash tools/build.sh s19
export STUDIO_S15_RELEASE=s19
python3 -B emulation/run.py --build s19 --test
python3 -B emulation/s19_preferences.py
python3 -B emulation/s6_av.py --build s19 --saved
python3 -B emulation/s16_runtime_monitor.py
for mode in regular native always slow nomem corrupt
do
  python3 -B emulation/s16_live_test.py --tree s19 --mode "$mode" || exit 1
done
gcc -std=c11 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined firmware/s19/check_rows.c -o ~/ml700d-work/s19-check-rows
~/ml700d-work/s19-check-rows
python3 -B emulation/s18_queue.py
python3 -B private/organization/s15_real_diagnose.py --number 3089 --timeout 460
```

发布版 autoexec.bin SHA-256 为 `c6904d07a2cae1d10dc542a44a3044c04bd98180673a79d5652e4733fbde85da`。

this software is based in part on the work of the Independent JPEG Group
