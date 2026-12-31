# Studio S10 · 快调面板与胶片槽位

[使用说明](../../README.md) · [交互预览](../../previews/s10/index.html) · [胶片调校](../../docs/film-s10.md) · [取景管线实验](experiments/README.md)

## 结构

[build.sh](../../tools/build.sh) 在独立工作树叠加至 S9。[apply_s10.py](../../tools/apply_s10.py) 在明确的挂接点增加 S10。替换次数与预期不符时中断。S10 复用 S9 叶片与 S4 胶卷资源，新增文字使用中文包。旧构建仍可单独选择。

- [popups.inc](popups.inc) 在内屏、P/Tv/Av/M、现代仪表持有显示权且无取景、拍摄、警告等占用时截取 Q 和方向键。打开魔灯宿主以取得主拨轮事件，防止普通拍照拨轮同时改曝光。菜单切换时转交显示权，按键回调不绘图、不等待属性。经典仪表和佳能页面使用原本的按键。
- [popup_params.inc](popup_params.inc) 定义选项、读值和可写条件。[s10_params.py](../../tools/s10_params.py) 单独观察静态白平衡属性。SET 由拍摄任务在可用状态下发起单次写入，检查属性长度、档位范围、原始值和预选目标的一致性，再轮询实际回报，最多约 250 ms。模拟镜头测试涵盖 EF-S 两端、非整档端点和 C.Fn 的半档／三分之一档。不向模拟机中没有镜头的光圈写入。
- [popup_paint.inc](popup_paint.inc) 复用待机状态栏和主题资源。完整帧在离屏画布构建，比较 720 像素行再拷贝。上部读数及高亮不变时可只重绘下部 225 行。冰蓝主题统一了跨宿主会变色的文字边缘灰阶。
- 展架片头的棕色使用固定深橙色索引，避免佳能重置调色板时闪为灰色。
- 退出时，在 700D LCD 的已知同一对页面内传递已显示的帧，限两次翻页及 320 ms，遇到其他模式或异常立即让出。佳能在关闭宿主时仍有硬件关屏、再开屏的过程。程序未阻止其关屏，也未改动曝光或自动关机时间。
- [slots.inc](slots.inc) 把每卷的 0、1、2、3 放进配置项 `studio.film.slots` 的连续两位，Gold 从最低两位开始。0 选择原配方。加载、取景、确认标记与显示共用同一目标。首次恢复记录与旧版兼容。
- AF 编码与机型相关，700D 虚拟机只返回 MF。上游的 `set_pic_quality` 同时写三项属性。两者均保留原厂设置路径。AF 镜头可用时按 SET 转到原生 AF，画质按 SET 转到佳能 Q 页后手动选画质。直接接管失败时可点屏幕暂时使用佳能。白平衡以 PH 读回为准，随后只尝试同步一次 LV，不伪造回报。
- [experiments](experiments/) 与 [电脑暗房](../../design/film-lab/README.md) 不进入固件或 SD 卡。实拍 JPEG 仍由佳能生成。

## 复验命令

在 WSL 的项目根目录运行。重建会刷新本地输出与调试符号。回退包和卡上发布清单对应当次发布的二进制，若要复现之前的校验，请先留存原构建。

```bash
bash tools/build.sh s10
(source ~/ml700d-work/env.sh && python3 -B tools/arm_test.py --s10)
python3 -B emulation/s10_lens_test.py
python3 -B emulation/s10_test.py
python3 -B emulation/s10_transition.py
python3 -B emulation/s10_write_test.py
python3 -B emulation/s10_dial_test.py
python3 -B emulation/s10_slots_test.py
python3 -B emulation/run.py --build s10 --test
python3 -B emulation/s6_av.py --build s10 --saved
python3 -B emulation/film_transition.py --build s10 --av --saved --repeat 2
```

- [面板测试](../../emulation/s10_test.py) 可加 `--publish`，通过后将 A、C、E 各 16 张 720×480 截图放进离线预览。截图无镜头，光圈和焦距显示横线。
- [过渡测试](../../emulation/s10_transition.py) 只在虚拟机中读取与 `DISPLAY_IS_ON` 相同的显示状态。它在每次截图的前后都记录状态，保留每张有变化的画面和时序。任一端亮屏时如果出现第三个页面或顶栏移动即报告失败。前后都关屏的缓冲内容单列，不代表实际 LCD 亮度。一次采样可重复之前的帧。
- [属性测试](../../emulation/s10_write_test.py) 和 [槽位测试](../../emulation/s10_slots_test.py) 用匹配构建的符号，只读仿真进程内的属性。前者覆盖六组设置往返，后者跨两次启动，检查 INFO 不改成像、保存多卷绑定、恢复原值和机内风格定义不变。
- [光圈选项测试](../../emulation/s10_lens_test.py) 执行实际的 ARM 选项表函数，镜头和 C.Fn 由测试提供。无法检验执行机构、原厂自动对焦、实际取景色彩和 LCD 物理响应。实机建议先在 Av 档验证光圈，再进入 Q 调 ISO，确认拨轮不会同时改光圈。
