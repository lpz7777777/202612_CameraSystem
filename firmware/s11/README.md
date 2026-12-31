# S11 · EOS 700D 1.1.5 机内显影

[机身使用与恢复](../../docs/film-s11.md) · [S10 基础版](../s10/README.md) · [构建入口](../../tools/apply_s11.py)

## 工作过程

1. S10 的 SET 装卷完成后，核对照片风格和白平衡偏移。只有已核实的配方才触发拍后处理。卡的 `ML/FILM` 带有十卷完整 33³ RGB16 数据、原始 .cube 文本、参数和按需加载的 JPEG 模块。曲线和色彩分区已计入 LUT，每张照片另算锐化、颗粒和光晕。[配方和空间效果](color/README.md)
2. [review.inc](review.inc) 只处理未缩放的内屏快速回看。`PROP_GUI_STATE` 回调投递事件，独立任务延迟 220 毫秒，核对显示页和尺寸，处理私有快照，再检查帧摘要及页地址后写回。半按、外屏、切页、关机或资源不足时不强制占用屏幕。普通 PLAY 页面不强刷，避免对已完成的成片重复施加效果。
3. [lab_shot.inc](lab_shot.inc) 预先检查下一张的预计路径，记录 `PROP_LAST_JOB_STATE` 起止，只接收同卡、未跳号、原先不存在的目标。文件夹和命名前缀须满足 DCF 字段长度。自动任务不会扫描照片库。手动任务永远另存。最多排队 8 项，关机后不自动补做。
4. [lab.inc](lab.inc) 低优先级任务等待单拍完成、文件大小稳定和空闲画面，校验 `JSTREAM.MO` 后调用 ML 模块加载器。该模块和符号表需配套，模块放于 `ML/FILM`，不在扩展列表中。仅首张需要加载模块。JPEG 工作区 512 KiB，全尺寸颜色处理约 993 KiB，单卷 211 KiB 左右。连续内存不足时允许借用受限的拍摄缓冲块，单块不超过 1,048,000 字节，禁止回退到 SRM。图像处理遇新拍摄、取景或回放可放弃临时结果并稍后重试。大量连续拍摄不保证每张都进入队列。
5. [JPEG 编解码](jpeg/README.md) 先处理 160×120 IFD1，再逐行处理全尺寸主图，保持原大小和元数据位置。没有可替换的佳能缩略图会拒绝自动换入。成片写到 OUT 的独占编号临时文件，检查关闭后的文件长度、JPEG 头尾及整文件 FNV-1a 校验。先把佳能 JPEG 改名到 BACKUP，确认大小，再把成片改为原名。失败尽量回滚。两次改名并非原子事务。断电的恢复方法见使用说明。

## 构建与测试

从项目根目录执行。可用 Windows Python 生成中文字形。用 Node.js 运行 `node firmware/s11/color/generate.cjs --check` 校验十个 LUT 与电脑默认值，修改配方后先更新电脑 .cube 再去掉 --check 重打包。S11 从原始 ML 源码、S10 及本层生成，发布目录不含佳能机身数据和照片。

```bash
source ~/ml700d-work/env.sh
bash tools/build.sh s11
python3 -B tools/arm_test.py --s11
python3 -B emulation/run.py --build s11 --test
python3 -B emulation/s11_develop.py
python3 -B emulation/s11_auto.py --side 864 --timeout 300
for mode in publish existing exif; do
    python3 -B emulation/s11_auto.py --side 48 --fault "$mode"
done
gcc -std=gnu11 -O2 -Wall -Wextra -Werror tools/s11_review_test.c firmware/s11/color/color.c -o ~/ml700d-work/s11-review
~/ml700d-work/s11-review
bash tools/s11_full_test.sh
```

最后一项需要本地私有照片备份，所有新图像仅在内存里处理。整机测试使用私有 ROM 和一次性卡镜像。正式版和仿真自动拍摄注入版分开，后者只在一次性目录添加模拟作业、文件编号及输入，不得写入真卡。

## 本机构建记录

- `autoexec.bin` 的 SHA-256 为 `C44AAC9E78DC9C0AAEEFC4A859C5479D1664853B3BC97FF19A9D726E3E5F70F7`。
- [菜单回归](../../private/emulation/700D-5u1xj9yd/)覆盖开机、胶卷与列表、十卷应用和还原、实时取景、语言切换和模块。[正式版显影测试](../../private/emulation/s11-develop-geevfzye/)用 720×480 色卡逐卷比较原始 LUT。24 色块 RGB 平均绝对偏差为 0.14–0.58，通道取值范围为 0–255。缺卷、损坏输入、重复手动输出与重启恢复均通过。
- [自动路径](../../private/emulation/s11-auto-da9mbfbb/)注入一次拍摄事件和合成照片，在模拟机内部跑完 Gold 200 的 5184×3456 主图和 160×120 缩略图。两者色块偏差分别为 0.43 与 0.70，备份字节相同，临时目录无残留。此次观察到完成状态约 24.8 秒，仅为这台电脑在运行其他测试时的仿真时间。改名失败、备份已存在、无可用缩略图三个故障用例均保留原片。
- 主机对本地一张 700D 实拍 JPEG 应用全部十卷，十张主图和十张缩略图都可解码且互不相同，其余 EXIF 和 XMP 保留。拍后显示路径用模拟 UYVY 内存检查十卷、显示页切换和低内存情况。**虚拟机无法实拍，也无法证明佳能 RAW+JPEG 回放会选择 JPEG 或及时刷新缓存。**

this software is based in part on the work of the Independent JPEG Group

[IJG 许可与改动说明](jpeg/README.md) · [原始许可](jpeg/IJG.txt)
