# Studio S14 · EOS 700D 1.1.5

[实机操作](../../docs/film-s14.md) · [构建包](../../build/700D.115-s14/) · [S13](../s13/README.md) · [备份与回退](../../private/README.md)

本机开发版。整机仿真和卡上文件核对已完成，机身上实际速度、连拍时争用及显示页切换仍需实测。以下 private 链接只供本机调试，含个人照片或相机信息，不宜随项目对外分发。

## 3087 的实拍结论

S13 使用 Fuji C200，Av、RAW+JPEG、5184×3456，照片风格为中性，白平衡偏移 B1 G2。与上次的 DCIM 清单相比新增一组照片，另有索引变化。没有遗留的临时显影文件。S13 只记异常和特定降级路径，正常显影可能不写日志。

- [基础 JPEG](../../private/backups/before-s14-20261221-024628/ML/FILM/BACKUP/100CANON/IMG_3087.JPG) 为 7,656,802 字节。[进阶 JPEG](../../private/camera/s13-new/DCIM/100CANON/IMG_3087.JPG) 为 8,114,118 字节。CR2 为 28,396,186 字节。两份 JPEG 的 FAT 写入时间相差 84 秒，包含可能的回看、等待和读写，无法分离出纯计算时间。
- 从基础图重算 3456 行，主图、EXIF、缩略图和整文件比对通过。缩略图从 8,217 变为 6,483 字节。[旧内核核验](../../private/organization/history/s14/s14-verify-input.log)和 [S14 整机测试](../../private/organization/history/s14/s14_real_3087_C.log)均与原有进阶成片逐字节相同，SHA-256 为 `a8bae1ca965a4592bc72e08a893051e80f327cae0870baf40d9b4bf9c3d24160`。后者在虚拟卡上模拟新拍事件，正常完成并生成缓存。
- ExifTool 读取 CR2 时提示一处轻微 MakerNotes 格式警告，同样见于 3085 和 3086。保留全部原文件，未改写 RAW 或已有照片。

## 后台显影

[构建脚本](../../tools/build.sh)将[调色代码](color/README.md)和 [JPEG 编解码器](jpeg/README.md)合并至按需加载的 JSTREAM.MO。早期试编版启动内存不足。调整后 autoexec.bin 从 593,664 降到 585,984 字节，通过正式版开机回归。启动文件校验值为 `cc697fd7dbe9b28c3ed3626311824d1dc14f610ac262efa805ff0514e71c520e`，必须与配套模块、符号表和语言包一起使用。

逐行调色把高光掩膜和锐化分组计算，保留十款配方的 LUT、颗粒、锐度、光晕和舍入。JPEG 加速涉及稀疏逆变换、ARMv5TE 色度采样和熵编码。[同图 ARM 测量](../../private/organization/profile_s14.py)使用 3087 的基础图和实际模块，统计执行经过的 ARM 指令槽，包括条件指令。

| 测量范围 | [S13](../../private/organization/history/s13/s13-3087-arm.json) | [S14](../../private/organization/history/s14/s14-3087-arm.json) | 降幅 |
| --- | ---: | ---: | ---: |
| 逐行调色 | 3,159,305,912 | 2,452,600,069 | 22.37% |
| 合计，含 JPEG 编解码、调色、缩略图和新版预览行 | 7,622,145,619 | 6,484,941,174 | 14.92% |

以上为 CPU 工作量指标。未计入写卡、回读校验、LCD 像素打包、等待或抢占，不能按比例折算实机秒数。保留整文件校验和基础 JPEG 备份。成功时在 `ML/FILM/S14.LOG` 记录 E00、是否生成缓存及各阶段毫秒数，详见[字段表](../../docs/film-s14.md#速度和异常记录)。

## PLAY 和查看器

[原生回放读卡跟踪](../../private/organization/s14-tests/paired.log)在 S14 虚拟机上使用 3086 的本地文件副本。RAW+JPEG 配对时，佳能 PLAY 从 CR2 请求 2,434,048 字节，覆盖内嵌预览，未读同名 JPG。仅放 JPG 时读完整张 JPEG。跟踪记录反映读卡来源，物理屏幕仍需实测。

[显影任务](lab.inc)允许在原生回放期间继续计算，等退出回放且相机空闲再核对源文件并换入成片。回看和显影期间的 PLAY 由佳能处理。队列完成后，待机按 PLAY 进入[只读查看器](play.inc)，再按 PLAY 返回原生。关机后查看器索引清空。

[缓存](cache.inc)在 5184×3456、4:2:2 的 JPEG 编码中直接使用量化后的系数生成 648×432 预览，成功提交成片后才登记。命中时读取 1,024 字节的 JPG 文件头和 560,128 字节的缓存，核对路径、大小、卷号、槽位、文件头和像素校验值。与读取 3087 全片相比，读入数据量减少约 93%。切换图片时保留上一张，拨轮连续输入时放弃过时请求。缓存不可用会尝试解码完整 JPG。最多循环使用 32 份预览，删除原图不会同步清理预览。

| [仿真记录](../../private/emulation/s14-view-_z9erq2v/observations.json) | 读取与准备画面 | 从输入至开始绘制标题 |
| --- | ---: | ---: |
| 首次打开第二张，命中 | 46 ms | 107 ms |
| 翻到第一张，命中 | 47 ms | 58 ms |
| 第二张，强制缺缓存 | 1,648 ms | 1,653 ms |
| 再开第二张，命中 | 43 ms | 132 ms |

[查看器回归](../../private/organization/s14-tests/vC.log)使用两张合成图和测试显示缓冲。缓冲中的缓存图与解码图逐字节一致。虚拟机截图只显示覆盖层，不代表真实 LCD 刷新效果。3087 另用 ARM 对照过编码时生成的 RGB 与旧版重新解码 JPG 的缩小图，结果相同。

## 验证与复现

- [正式包启动与按键](../../private/organization/s14-tests/regC.log) · [整机截图](../../private/emulation/700D-fwszf2z4/) · [十卷显影和异常输入](../../private/organization/s14-tests/devC.log)
- [基准自动显影](../../private/organization/s14-tests/baseC.log) · [连拍及换卷](../../private/organization/s14-tests/queueC.log) · [DMA 内存不足](../../private/organization/s14-tests/dmaC.log) · [强制释放、重开与四份备份](../../private/organization/s14-tests/pressureC.log)
- [换入失败](../../private/organization/s14-tests/publishC.log)、[同名备份冲突](../../private/organization/s14-tests/existingC.log)、[EXIF 不满足要求](../../private/organization/s14-tests/exifC.log)、[内存持续不足](../../private/organization/s14-tests/memoryC.log)均保留原文件。[短时内存不足](../../private/organization/s14-tests/transientC.log)重试成功。涉及快门事件、异常注入和显示缓冲的临时测试版只用于虚拟卡。

在项目根目录的 WSL 终端运行。重建会替换本机输出目录。队列测试中的基准路径指向本轮样本，重新生成基准时应换为新输出目录。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s14
python3 -B tools/arm_test.py --s14
python3 -B emulation/run.py --build s14 --test
python3 -B emulation/s14_develop.py
python3 -B emulation/s14_auto.py --side 864 --timeout 150
baseline=private/emulation/s14-auto-6t982kyb/DCIM/100CANON/IMG_0001.JPG
python3 -B emulation/s14_queue.py --baseline "$baseline"
python3 -B emulation/s14_queue.py --borrow-dma --baseline "$baseline"
python3 -B emulation/s14_pressure.py --baseline "$baseline"
python3 -B emulation/s14_view_test.py
for fault in publish existing exif memory transient
do
    python3 -B emulation/s14_auto.py --fault "$fault" --timeout 150 || exit 1
done
python3 -B private/organization/s14_real_diagnose.py --number 3087
python3 -B private/organization/s14_native_play.py --build s14 --case pair jpeg
python3 -B private/organization/profile_s14.py s13
python3 -B private/organization/profile_s14.py s14
~~~

this software is based in part on the work of the Independent JPEG Group
