# Studio S17 · 相册原图回放

[按键和限制](../../docs/film-s17.md) · [本机对照页](../../private/organization/s17-tests/compare.html) · [解码测试](accel/README.md) · [发布文件](../../build/700D.115-s17/) · [S16 回退](../../private/README.md)

## 实机反馈与修改

S16 的 VIEW.LOG 记录了 110 个 DCIM 项，bmp=0、hits=0、tiles=19、fallback=14、detail=0。该次使用原生 YUV 显示页。fallback 只计尝试，旧日志无法证明多少次完成。旧版单张首先把 160 × 120 EXIF 缩略图的约 160 × 106 有效区域放到 648 × 432。翻片、INFO 等操作会打断后续主图读取，超时或失败还可能停留在小图。

S17 将内嵌小图限制在九宫格。单张和放大均从 DCIM 主 JPEG 读取。最新显影缓存可作为过渡，随后仍从主图解码。若读取失败则明确标明，不将过渡画面标成已完成的原图。进度条有效时上一次画面可能尚未撤下，完成后核对文件名。浏览只读照片，日志只写到 ML/FILM。新拍显影、PV14 快速预览和配对 RAW 仍按 S16 的规则管理。

| 档位 | 5184 × 3456 输入时的源范围 | 处理 |
| --- | --- | --- |
| 全图 | 5184 × 3456 | 主图 1/4 IDCT，1296 × 864 再缩到 720 × 480 |
| 2× | 2592 × 1728 | 1/2 IDCT，取 1296 × 864 再缩放 |
| 4× | 1296 × 864 | 原尺寸 IDCT，裁剪再缩放 |
| 1:1 | 720 × 480 | 原尺寸 IDCT，跳过缩放和额外锐化 |

[滤镜](gallery/filter.inc) 对前三档执行水平及垂直两次 Lanczos-2，9 个源像素对应 5 个目标像素，系数用 Q6 定点数。8 行缓存约 34 KiB。1:1 直接把两枚独立亮度样本和共享色度打包成 UYVY。最终精度受 LCD、JPEG 和色度采样限制。对照材料只比较仿真显示数据与软件参考，未获取原厂屏幕的像素对照。

[回放任务](gallery/viewer.inc) 可借用 691263 字节的仪表画布，也可分 16 段，每段 43200 字节。原厂像素单独保留，交还时核对页地址和内容。停留后预读浏览方向上的相邻照片，翻到正在预读的目标时沿用该任务。INFO 在读图间隙更新。读取其他目标或退出才需要取消过期请求。异常时丢弃未完成的解码，必要时使用备用位图页。显影的快速预览文件格式仍为 648 × 432，避免破坏旧文件。

## 仿真与核对

正式构建 B 的 autoexec.bin SHA-256 为 `f9b407d6a2e257e9333dec8a50413e364b694a195d0edad6ce365481f19f93e7`。机身 ROM 未改写。[整合脚本](../../tools/s17_gallery.py) 在独立工作树中应用于 S16 之后。JPEG 模块及其授权说明见 [accel](accel/README.md)。

- [实际仿真帧](../../private/emulation/s17-yuv-fv9oscl5/quality.json) 与 Pillow 的原图高质量缩放进行逐像素亮度比对。四张全图的平均绝对误差分别为 0.569、0.537、0.544、0.390 级。内嵌小图双三次放大的对应误差为 5.766、6.472、6.491、5.537 级。量程为 0–255。3089 中央 1:1 选区直接与原图裁剪比，平均绝对误差 0.051 级。不能把该数据解释成比原厂回放提升的倍数。
- [回放验证](../../private/organization/s17-tests/yuv-B.log) 使用带越界检测的私有 YUV 页和 11 张完整 JPEG。检查放大平移、连续跳片、首尾像素、还原和退出，回到全图与进入放大前逐字节一致。[额外测试](../../private/organization/s17-tests/yuv-B-missing.log) 放慢仿真预读，确认 INFO 可在读取中刷新，接管目标照片未重新解码。模拟第二次打开时没有 YUV 页，备用 BMP 生效。
- [索引验证](../../private/organization/s17-tests/index-B.log) 在一次性虚拟卡上放入 110 个真实照片文件头，检查 13 页缩略图、跨页、循环与原图截断。原图截断时不以小图替代。所有 110 张物理卡 JPEG 均为 5184 × 3456 基线 4:2:2。
- [新拍仿真](../../private/organization/s17-tests/realB.log) 以 3089 基础照片和配对 CR2 进行。显影 JPEG 与既有参考逐字节一致，原始基础图备份和 CR2 完好。首次 PLAY 以及同一虚拟卡重启后均命中快速缓存并显示高清主图。
- [Av 档](../../private/organization/s17-tests/avB.log) 抽查 585 帧并验证取景选片、取消和返回。[取景渲染](../../private/organization/s17-tests/lvB.log) 的十卷合成画面均通过。整机回归第一次未触发取景组合键，[单独复测](../../private/organization/s17-tests/regFinal.log) 已触发并通过选片、保留和取消检查，实际机身组合键时序仍需复测。
- [内存检查](../../private/organization/s17-tests/monitorB.log) 中，13 项监测、Q 及四方向键通过。DryOS 小块堆 107184 字节，峰值 84568 字节，剩余 22616 字节。实机模块、内存和卡速不同，可能跳过预读。没有用仿真时间推算实机时间。

### 日志

S17 V00 表示相册正常退出。hd 是主图提交数，ms 是最近一次前台主图解码的毫秒数，warm 和 used 为完成预读和命中次数，join 为从后台直接接管的次数，tiles 仅统计九宫格小图。cancel 是取消过期读取次数。err 表示失败次数，why 记录最近的失败阶段，1 文件打开、2 内存、3 JPEG 头或尺寸、4 跳行、5 扫描行、6 解码结束、7 既有记录校验、8 超时。BMP 模式下颜色有限。原生 PLAY 始终可通过第二次按键进入。

### 本机复测

WSL 下从项目根目录执行。重建会覆盖对应发布目录，请先保留要复测的版本。仿真仅使用临时卡和已备份的样本。测试文件沿用引入它们的版本号。

```sh
source ~/ml700d-work/env.sh
bash tools/build.sh s17
export STUDIO_S15_RELEASE=s17
python3 -B emulation/s17_gallery.py
python3 -B emulation/s17_yuv.py
python3 -B emulation/s17_yuv.py --join --missing
python3 -B emulation/s17_index.py
python3 -B emulation/s17_filter.py
python3 -B private/organization/s15_real_diagnose.py --number 3089
python3 -B emulation/run.py --build s17 --test
python3 -B emulation/s6_av.py --build s17 --saved
python3 -B emulation/s16_runtime_monitor.py
python3 -B emulation/s16_live_test.py --tree s17
```

Windows Python 下把下述目录替换为本轮普通 s17_yuv.py 输出。生成的对照页含照片画面，只保存在本机。

```powershell
python -B emulation/s17_quality.py private/emulation/s17-yuv-fv9oscl5
python -B emulation/s17_compare.py private/emulation/s17-yuv-fv9oscl5
```

this software is based in part on the work of the Independent JPEG Group
