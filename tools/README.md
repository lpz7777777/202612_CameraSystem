# 开发工具

[S39 构建说明](../docs/BUILD.md) · [源码索引](../index.html) · [版本目录](../docs/versions.md)

执行 `python -B tools/catalog.py` 按 Git 已跟踪路径生成仓库索引。要查看本机工作区和旧仿真记录，使用 `python -B tools/catalog.py --local`，本地版本目录在 `docs/versions.local.md`。

构建 S37.1 用 `bash tools/build.sh s37a`。S37 保留为 `s37`。

[S37 工具与构建](../docs/studio-s37.md) · [实测](../private/organization/s37-tests/field.html) · [源码](../firmware/s37/README.md) · [研究](../research/s37/README.md)

[S36.1 构建](build_link.sh)使用 bash tools/build.sh s36a。版本目录由 [catalog.py](catalog.py) 生成，再用 [verify_s36_docs.py](verify_s36_docs.py) 验证本地链接。

## 空间维护

[compact_history.py](compact_history.py) 在 Windows 核验历史备份和照片的 SHA-256，再按相同内容合并存储。[prune_wsl_work.py](prune_wsl_work.py) 在 WSL 识别临时编译和仿真目录，保留所有路径标记所引用的工作树。两者默认仅检查或估算，使用新的报告路径和 `--apply` 才会进行整理。上次执行结果见 [空间整理记录](../private/organization/storage-cleanup/README.md)。

[S29.2 构建](build_link.sh)运行 `bash tools/build.sh s29b`。[更新说明](../firmware/link/README.md) · [联机读数](../studio-link/probe.py) · [统一日志工具](s28_log.py) 兼容 S28 和 S29.1 的 play 字段，常规统计排除重开任务。

[S29.1 构建](build_s29a.sh) · [JP29 v2/v3](s29a_trace.py) · [版本索引](../docs/versions.md)。在 WSL 项目根运行 `bash tools/build.sh s29a`。在 Windows 使用 `python -B -X utf8 tools/s29a_trace.py E:/` 读取诊断记录，按卡实际盘符替换。显影用 [s28_log.py](s28_log.py)。

[生成目录](catalog.py)可用 `python -B -X utf8 tools/catalog.py` 重建离线文件列表、版本目录和旧仿真目录索引。[旧输出归档](organize_runs.py)固定本批次截止时间，默认只扫描，不自动清理。

[S29 构建](build_s29.sh) · [记录分析器](s29_trace.py) · [实机操作](../docs/studio-s29.md)。`python -B -X utf8 tools/s29_trace.py E:/` 仅处理 JP 编号日志。显影仍使用 s28_log.py。

从项目根目录执行命令。修改前先看[固件各层的分工](../firmware/README.md)，构建完成后到[输出目录](../build/README.md)核对文件。这里的脚本不会自动更新 SD 卡。

## 构建 S28

在已有的 WSL Ubuntu 环境中运行。需要 Bash、Python 3、Make、patch 和 ARM 交叉编译器。脚本优先使用 `~/ml700d-work/env/usr/bin/arm-none-eabi-gcc`。

```bash
bash tools/build.sh s28
```

[build.sh](build.sh) 转入 [S28 专用构建](build_s28.sh)，校验 `vendor/magiclantern-ed3e7c0df.tar.gz` 的 SHA-256，解压到新的 WSL 工作目录，应用补丁，编译 700D.115，调用 [pack_language.py](pack_language.py) 组装语言包，最后写入 [700D.115-s28](../build/700D.115-s28/)。终端会打印源码目录和启动文件的校验值。失败时查看本次源码目录中的 `make.log`。成功后 `~/ml700d-work/s28.path` 指向对应的源码目录。回放测试需设置 `STUDIO_S15_RELEASE=s28`，见[复测命令](../firmware/s28/README.md)。

需要旧版时，ZH1 使用 `camera`，S2 使用 `studio`，S3 至 S25 使用小写版本号。省略参数默认构建 ZH1。`qemu` 生成单独的调试版，输出到 `private/qemu-only/`，不可用于实机。

## 只在素材或词条变化后重新生成资源

以下命令在 Windows 的项目根目录运行。除 `--check` 外，生成命令会改写 [firmware](../firmware/) 下的相应文件。

| 改动 | 命令及结果 |
| --- | --- |
| S28 展架 | [打包](../firmware/s28/pack_shelf.py) · [机内解码与显示](../firmware/s28/src/menu/) · [无损校验](../firmware/s28/display/test_shelf.c) |
| S28 资源 | [生成构图线](../firmware/s28/lv_guides.py) · `python -B tools/studio_glyphs.py --s28` · [S27 日志](s27_log.py) · [S26 日志](s26_log.py) · [S25 日志](s25_log.py) · [S24 日志](s24_log.py) · [S23 日志](s23_log.py) |
| 旧版 S22 运行时 | [S22 日志](s22_log.py) · [第一阶段](../firmware/s22/README.md) |
| S28 运行时 | [分段日志解析](s28_log.py) · [只读检查 PND、JOK 及原件](s23_queue.py) · [命令和限制](../docs/studio-s28.md#日志与性能) · [字段、事件和设备测试](../firmware/s28/README.md) |
| S21 兼容预览与续作 | [核验 CR2 与原件](check_s21_preview.py) · [显影任务](s21_work.py) · [加速](../firmware/s21/accel/README.md) · [调色](../firmware/s21/experiment/README.md) |
| S20 配对预览 | [只读复查新照片](check_s20_preview.py) · [接入显影](s20_raw.py) · [格式与保护](../firmware/s20/README.md) · 中文词条变更后运行 `python -B tools/studio_glyphs.py --s20` |
| S19 按需取景 | [取景策略](s19_live.py) · [行转换](../firmware/s19/row.h) · [验证](../firmware/s19/README.md) · [CR2 只读分析](cr2_preview_probe.py) |
| S18 原生回放 | [移除独立查看器及写回保护](s18_native.py) · [编解码构建](../firmware/s18/accel/build.sh) · [验证](../firmware/s18/README.md) |
| S17 主图回放 | [应用脚本](s17_gallery.py)、[显示管线](../firmware/s17/gallery/) 与 [JPEG 选区解码](../firmware/s17/accel/README.md)。 |
| S16 运行、取景和相册 | [运行时](s16_runtime.py)、[取景](s16_live.py)、[相册](s16_gallery.py) 和[复测步骤](../firmware/s16/README.md)。 |
| S15 系统性能与回放 | [中文和模块](s15_core.py)、[图形资源](s15_surface.py)、[系统整合](apply_s15.py)和[复测步骤](../firmware/s15/README.md)。 |
| S14 速度与查看器 | [apply_s14.py](apply_s14.py) 和[验证步骤](../firmware/s14/README.md)。 |
| S13 内存与报错 | [apply_s13.py](apply_s13.py) 配合 [codec.ld](../firmware/s13/codec.ld) 和 S12 编解码器，见[验证步骤](../firmware/s13/README.md)。 |
| S12 排队显影 | [apply_s12.py](apply_s12.py) 加入连续拍摄、状态保存、JPEG 查看器与优化内核，见[验证步骤](../firmware/s12/README.md)。 |
| S11 自动显影 | [apply_s11.py](apply_s11.py) 叠加在 S10 之上，见[生成配方、仿真与全尺寸测试](../firmware/s11/README.md)。 |
| S10 面板与槽位 | [apply_s10.py](apply_s10.py) 叠加在 S9 之上。见[测试命令](../firmware/s10/README.md)。 |
| S9 细分光圈 | [s9_iris.py](s9_iris.py) 在 S8 资源基础上生成配套的 dials.dat 与 panel_meta.h。见[叶片说明](../firmware/s9/iris/README.md)。 |
| S8 的 A、C、E 仪表画面 | `python -B tools/s8_assets.py` 调用 [s8_iris.py](s8_iris.py) 与 [s8_rolls.py](s8_rolls.py)，同时更新 `s8/dials.dat` 和 `s8/src/panel_meta.h`。依赖 Pillow、NumPy、Windows 字体及 `build/s8-art/DejaVuSans-Bold.ttf`。 |
| S15 中文字形 | `python -B tools/studio_glyphs.py --s15` 合并至 S15 的全部标签并生成字体。 |
| S10 中文字形 | `python -B tools/studio_glyphs.py --s10` 基于 S8 标签和快调新增词条生成字形。 |
| S8 中文字形 | `python -B tools/studio_glyphs.py --s8` 从 `vendor/fusion-pixel-sc-5.3.1.tgz` 生成 `s8/extra.glyphs`。依赖 fontTools 和 Pillow。 |
| 十款胶片的参数和文案 | 修改 [stocks.json](../firmware/s3/stocks.json) 后运行 `python -B tools/s3_stocks.py`，同步生成配方表和译文。加 `--check` 可只做校验。 |
| 旧版和共用的胶卷图 | [s3_art.py](s3_art.py) 生成 S3 的 `rolls.dat`，[s4_art.py](s4_art.py) 生成 S4 至 S10 共用的 `shelf.dat`。变更胶片名称或顺序时也要核对仪表 C 上的胶卷。 |

`apply_*.py` 和 [s4_keys.py](s4_keys.py) 依赖临时源码目录与补丁顺序，由构建脚本调用。在项目根目录直接运行它们会找不到对应源码。

## 验证 S15 的 ARM 组件和既有界面

在 WSL 项目根目录运行。第一项需要主机 GCC 与相应的检测运行库。第二项需要本机编译结果、Unicorn 和 pyelftools。

```bash
python3 -B tools/film_test/run.py --version s6 --sanitize
source ~/ml700d-work/env.sh
python3 -B tools/arm_test.py --s15
```

- [胶片主机测试](film_test/README.md)覆盖 S9 沿用的 S6 胶片逻辑、白平衡恢复和取景按键。
- [ARM 组件测试](arm_test.py)检查中英文切换、异常语言包、45 张胶卷图块及 仪表图块的边界，另核对 98 个叶片位置和橙弧变化。中英文绘制样本保存在 [checks/arm](../build/checks/arm/)。
- 菜单切换、仪表刷新和完整启动按[仿真说明](../emulation/README.md)验证。实机触摸、拨轮响应及实际拍摄效果还需用机身确认。
