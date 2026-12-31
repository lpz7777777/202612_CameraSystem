# 700D 接线时能做什么

这里分开记录四件事。电脑收到一帧图像、机身收到了命令、佳能切换了页面、照片成功保存，各有各的证据。**最稳妥的第一项是离屏查看 Studio 界面**。即使佳能接线时关闭机身 LCD，开发者仍可尝试读 Studio 自己绘制的那一帧。接线实机能否打开菜单、进入回放或拍照，需要再看当前机身状态。

## 已有实机记录

[S29.2 接线记录](../../../private/organization/link-tests/README.md)内，用户反馈 PLAY 无反应，并执行过一次约五秒的半按。[复核结果](baseline.json)覆盖 242 个已授权样本，机身时钟跨度 158.031 秒，最大间隔 750 毫秒。所有样本的 `busy`、`play`、`state` 都为零。另两次状态回复在授权失效后，没有完整字段。

- `state` 是显影状态，`play` 是 `studio_lab_play_drops`。它在显影让出照片池、放弃一次未提交尝试时累加，见 `src/pause.inc:38–51`。无显影任务时进入回放完全可能不增加这个计数。
- `src/studio_link.inc:120–151` 的 `sl_busy()` 综合显影、任务、半按、取景、回放、刚拍完等因素。该批样本没有测到这些条件持续成立。采样间隔内的短事件、按键是否到达、UI 是否锁定都无法据此判定。
- S30 编译树的 `src/property.h:73` 声明 `PROP_USBDEVICE_CONNECT`，所查核心没有订阅该属性。700D 平台未给出可识别“USB 页”的常量。接线时的 `gui_state` 和 `CURRENT_GUI_MODE` 无法从已有 S29.2 记录还原。

## 判断页面时需要同时看的状态

依据 S30 编译树 `platform/700D.115/consts.h:57–104,166,227–228`、`src/gui-common.h:212–231`、`src/propvalues.c:85,116`、`src/menu.c:215,344,6024`。下表给出 S30.1 的[状态字段](../../../firmware/s30/remote/apply.py)如何对应机内状态。

| 观测 | 可以判定 | 仍需确认 |
| --- | --- | --- |
| `gui` | `PROP_GUI_STATE`。0 空闲，1 回放或菜单，2 警告，3 快速回看，9 Q，12 快速回看放大 | 空闲也可能是 Studio 快捷首页 |
| `dialog` | `CURRENT_GUI_MODE`。1 为播放模式号，2 为普通拍照时的菜单宿主模式号 | 模式号 2 也可能只有佳能菜单 |
| `menu` | `gui_menu_shown()` 返回 `menu_shown` | 弹窗、打开途中、透明预览都可能借用此标志 |
| `screen` | 显示状态对象非空且 `current_state != 0` | 亮屏不保证某页已绘制 |
| `locked` | `icu_uilock & 0xffff`。最低位为快门锁 | 零只代表未见该锁，接线模式仍可能不接受动作 |
| `playback` | `gui == 1 && dialog == 1` | 快速回看单独判断。可见回放还要亮屏与实际画面 |
| `file` | 当前拍摄卡的文件号 | 有换目录、回卷、缓存更新延迟。文件号变化仍不保证文件完整或显影完成 |

**快捷首页的特殊路径**。`studio_direct_quick` 允许在 `gui=0, dialog=0` 上显示快捷首页。完整判断可参考 `src/jp_snapshot.inc:12–16`。普通拍摄时若出现 `menu=1`，需分别确认佳能菜单宿主已就绪，或快捷首页仍位于 `studio_shoot_dialog()`。排除 `studio_popup_active()`、`studio_preview`、`studio_menu_opening` 和页面交接，才能把一次切页算作完成。`studio_shoot_dialog()` 还核对 `ShootOlcApp_handler`、无外接显示、无拍摄任务、无清洁等条件。

## 逐项评估

| 路径 | 本地证据与限制 | 验收依据 |
| --- | --- | --- |
| 离屏预览 | [surface.inc](../../../firmware/s30/remote/surface.inc)使用 Studio 画布。新绘制、取景接管或授权变化都可能使帧失效 | 同一有效编号的完整帧，分块中途失效就丢弃。离屏图只能证明渲染路径可用 |
| 开关 ML 菜单 | `src/menu.c:6675,6742` 的实体垃圾桶入口要求非景深预览、空闲或允许关闭已开菜单。`gui_open_menu()` 只投递信号。`5919,6215` 在警告、清洁、模式改变、非回放关屏时会拒绝或关闭 | 只在正确拍摄对话框执行一次，检查前后 `menu` 和宿主。避免向佳能回放或删除确认页发送垃圾桶键 |
| PLAY | `src/menu.c:5490,5742` 中，实体 PLAY 在胶片页可尝试取景预览，其他情况可能变成 Q 动作。`src/popups.inc:240` 还可能先关弹窗 | 待机亮屏且未锁、无菜单和弹窗时单发，检查 `playback=1`。`src/gui-common.c:753` 的 `enter_play_mode()` 也会等待并超时，调用本身不确认成功 |
| 模拟键 | `src/gui-common.c:713` 和 S30 ARM ELF 都显示 `fake_simple_button` 在 `icu_uilock & 0xfffe` 非零时拒绝非负键码，也会在关机时退出，函数无结果。`src/studio_input.inc` 的 `ST_KEY_CONTINUE` 后还可能被模块或菜单拦下 | 保持功能白名单。区分物理输入、合成输入、请求受理、最终页面。不会把“已发出”标为“佳能已响应” |
| 半按 | `src/debug.c:1849` 与 ELF 确认半按用平台状态并排除景深预览。`PROP_HALF_SHUTTER` 在 `src/property.h:109` 注明只在取景更新。`BGMT_PRESS_HALFSHUTTER` 只是界面事件。`src/lens.c:2395–2413` 的 `SW1/SW2` 是另两种属性请求，最多各等待 1000 毫秒且不返回确认 | 适合先只读观察物理半按与任务变化。无远端持续按压。以后若需要诊断，可分开统计实体按键、半按状态边沿和任务事件 |
| 单拍 | 700D 的 `src/lens.c:1032–1145` 普通非反光镜预升路径最终走 `Release`。`lens_take_picture(0,...)` 前面仍会等待最多 64 秒，等待结束没有成功标志。`src/shoot.c:4722` 还可触发模块钩子与 B 门 | 只在机身单独授权、单张驱动、正常 P/Av/Tv/M、非 B 门、未锁、无预升、可写且有空闲容量时一次尝试。观察工作状态、文件号与新照片。迟到或结果未知不重试 |

`src/gui.c:133–163` 在 ML 路由阶段保留合成输入标记，转入佳能前去掉。`src/menu.c:5700` 仅在实体 SET 选择处理期间提供 `sl_set_key`，联机授权及安装都检查当前任务。保留此约束，不为 USB 模拟确认、不解除佳能界面锁、不强制亮屏。`sl_keep` 只决定跨重启的传输选择，机身额外调试授权 `rs_lab` 单独核验。

## 最少插拔的验证顺序

1. 单个电脑端会话先留一组稳定状态。不改权限，不发按键，不同时打开其他相机控制程序。
2. 已在机身选择 Panel 时，优先试离屏仪表和菜单，按帧号验证完整性。若显示关闭、佳能锁定或当前对话框不符，可继续研究离屏绘图，停止真机操作投递。
3. 仅在明确的正常拍摄页面依次验证菜单开、菜单关、PLAY。每次等状态稳定后再继续。进入 PLAY 后无法可靠退出时停下，避免盲目补发可能产生不同动作的键。
4. 单拍另做独立验收。只有用户已经在机身选定一次单拍、确实愿意新建照片时才尝试。记录基线、请求序号、返回结果、文件号与后续显影日志。无新文件或无法复核时标记未确认。

## 离线复核

在工程根目录运行 `python -B research/s30/remote/audit.py` 复查旧记录。WSL 里可追加比对本机 S30 编译产物的六个函数及导出表。

```bash
source ~/ml700d-work/env.sh
python3 -B research/s30/remote/audit.py --tree "$(cat ~/ml700d-work/s30.path)"
```

[复核脚本](audit.py)仅使用既有记录和本地编译文件。以上行号指 S30 的生成树，S30.1 注入新代码后可能变化。指令特征针对本次编译器，重新编译后应以函数名和实际指令为准。该检查没有访问相机或发出 USB 指令。

## S30.1 模拟机身按键

在相同的 WSL 工具链环境下运行 `python3 -B firmware/s30/remote/tests/boot.py`。[三次开机测试](../../../firmware/s30/remote/tests/boot.py)比较发布版与构建树中的 `autoexec.bin`，随后只在临时虚拟卡上测试。每次关机通过配置文件复查长期设置。结果按程序摘要保存在 [boot](../../../private/organization/s30a-tests/boot/)。

发布文件 `2bc564a30327` 的[22 组状态](../../../private/organization/s30a-tests/boot/2bc564a30327/states.json)通过。模拟的实体 SET 操作包括以下场景。

1. 「调试」[第 7 行 USB 调试](../../../private/organization/s30a-tests/boot/2bc564a30327/lab1.png)在 OFF 和 Read 时都不能启用。第 6 行 USB 长期选 Upload 后，拨轮正反转均不授权，第 7 行 SET 可轮换 Panel、Shot x1 和 OFF。
2. 保留 [Shot x1](../../../private/organization/s30a-tests/boot/2bc564a30327/lab-shot-again.png) 退出菜单并关机。重启后 `sl_access=sl_keep=2`，`rs_lab=0`。再选择 Panel 后撤销长期权限，三项即时归零。
3. 第三次开机三项仍为零。三次关机后虚拟卡中 `studio.usb.remember` 分别为 2、0、0，缺省值按 0 处理。此测试未发出任何 PTP 或拍摄请求，不验证接线状态下佳能是否响应控制。
