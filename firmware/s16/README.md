# Studio S16 · EOS 700D 1.1.5

[相机操作](../../docs/film-s16.md) · [发布文件](../../build/700D.115-s16/) · [S15a 回退](../../private/README.md) · [卡上回读](../../private/backups/before-s16-20261221-040529-verified.json)

本版是从存储卡启动的 Magic Lantern 扩展，未改写机身 ROM。S15a 的 PLAY 修复已获实机确认。S16 的验证覆盖主机、ARM 指令模拟及 QEMU 整机，尚无本版机身测量。

## 结构

| 组件 | 职责 |
| --- | --- |
| [运行时](runtime/README.md) · [应用脚本](../../tools/s16_runtime.py) | 管理 Studio 功能的内存申请、现有任务间的事件和状态。拍摄优先。预加载仅在空闲回放时使用普通内存 |
| [显示交接](runtime/runtime.inc) · [共享画布](live/shared.inc) | 仪表、菜单、弹窗、取景和回放检查屏幕所有者，交接时丢弃过期绘制。仪表、1× 取景和相册可轮流使用同一块 691263 字节画布 |
| [实时取景](live/README.md) · [应用脚本](../../tools/s16_live.py) | 逐卷取用 S10 预览表。LCD 输出与原始输入分开，异常时退出增强预览 |
| [JPEG 优化与硬件核查](accel/README.md) | 定点编码、缩略图与按行读取。现有 700D 适配没有经验证的第三方彩色 JPEG 硬编解码通路，保留软件实现 |
| [图库](gallery/) · [应用脚本](../../tools/s16_gallery.py) | 机内建立 DCF 索引、按需读 EXIF、九宫格、预载、原图选区及显示恢复 |

### 回放内存和取消

按键任务只改变请求。原有的 film_play 任务负责读取与绘制。索引限 512 个条目，依照目录号及文件号逆序选择。使用 648 × 432 的 UYVY 画面，每帧 559872 字节，可借用共享画布或分为 16 段。原厂页面在接管时单独保留，不拿去预载。合适的内存不足时跳过预载，原生页不可用时使用位图。借用画布及预载均在关闭相册时归还。刚从取景退出时，取景输出页需等显示回调解除引用，期间回放可能用分段申请。

历史照片优先解码 EXIF IFD1 缩略图，再读缩小的整张 JPEG。停留后向浏览方向预读一张，放大时优先沿用已有全图。输入、位置或倍率变化会令旧请求失效，读取、解码和上屏分别复查。呈现原图选区时跳过前面的 MCU 行，遇到边界和未完整解码的行仍按 JPEG 规则读取。屏幕的「原图细节」表示本次选区已从 JPEG 读取。8× 时全尺寸图为 1:1。无法读取或任务被取消时不把未完成的解码当作原图细节。

历史浏览不产生照片文件或额外缩略图库。保留新拍显影的 PV14 缓存布局，文件号减一再模 32。新写入文件的预留区增加路径关联、长度及校验值。重启后以实际 DCIM 文件为准，检查头部和像素校验，失效则尝试读取 JPEG。查看器无文件删除入口。详见 [相册按键、限制与日志](../../docs/film-s16.md)。

## 发布版 C 核对

- 启动文件 SHA-256 为 `8417ba5f980d990f334158fef13240623e106976d08e1af62da83f70cbe08186`。配套 JSTREAM.MO 为 `c7cbbdb8b65b261988e2939fcc4f4e4c3232d06b07e43959712186c2f76b05ed`。82 个发布文件均经物理卡回读。80 项原有内容未变。[DCIM 的 222 个文件](../../private/organization/history/s16/s16-dcim-verified.json)与备份清单逐个一致。
- [常规回归](../../private/organization/s16-tests/regC.log) 和 [Av 档](../../private/organization/s16-tests/avC.log) 测试覆盖十卷设置回读、分类与列表、取消和保留、待机与快捷页，Av 档抽查 587 帧。13 项性能监测、Q 和四方向弹窗通过。[运行与队列记录](../../private/emulation/s16-rtc-yJBVzzVV/) 中小块 malloc 堆 109744 字节，本轮峰值 84568 字节，差 25176 字节。实机其他模块可能进一步消耗内存。
- 正常和受限内存两次连拍仿真各完成四张。暂停前后分别为 16% 和 19%，随后均达到 100%。[3089 加配对 RAW](../../private/organization/s16-tests/realC.log) 的进阶 JPEG 逐字节一致，基础版和 CR2 完好。用未改动的发布程序在同一虚拟卡重启后命中新拍缓存。[3086 禁用 PIN](../../private/organization/s16-tests/memC.log) 时无快速预览，JPEG 仍与参考一致。
- [取景合成输入](../../private/organization/s16-tests/liveCheckC.log) 对比十卷完整输出，资源不足和坏表回退正常。早期测试在处理过程中抽样单个模拟指针，可能读到正在注入的原图。测试现改在同步调用完成后记录指针与卷号，仍逐字节比对 691200 字节输出、原图与保护区。
- [历史照片](../../private/organization/s16-tests/albumC.log) 使用 11 个完整 JPEG 文件，验证预载命中、EXIF、索引、翻片、放大平移、读取细节、两次退出及文件不变。[索引测试](../../private/organization/s16-tests/indexC.log) 另用 110 张本地副本的前 64 KiB，在临时虚拟卡读出全部缩略图，逐页翻完 13 页并测试循环、截断与快速取消。标准 QEMU 缺少真实显示页，[备用位图示例](../../private/emulation/s16-gallery-yajs3fwt/body-grid-right.png) 颜色有限。
- [合成 YUV 复测](../../emulation/s16_yuv.py) 的两次打开合计 17 次交换，PLAY 与 MENU 恢复的内容和原页逐字节一致。第二次打开缺页时改用 BMP，未向失效地址提交。不包含原厂实际传感器或屏幕刷新时序。
- [编码与解码测试](accel/README.md) 中，3088 Gold 200 显影全流程 ARM 指令槽减少 3.93%。3089 原图中心 432 行的跳行读取相对同版逐行读减少 51.29%。机内处理秒数、帧率、色准、发热、快速移动时的撕裂、触摸及各种模式交接还需实机检查。

## 本机重现

在 WSL 项目根目录执行。测试用临时卡与本机备份，不会向物理卡写入。重建会替换本机对应版本的编译产物，已交付的版本应先另存。

```sh
source ~/ml700d-work/env.sh
bash tools/build.sh s16
export STUDIO_S15_RELEASE=s16
python3 -B emulation/run.py --build s16 --test
python3 -B emulation/s6_av.py --build s16 --saved
python3 -B emulation/s16_runtime_monitor.py
python3 -B emulation/s16_runtime_queue.py
python3 -B emulation/s16_runtime_queue.py --borrow-dma
python3 -B emulation/s16_live_test.py
python3 -B emulation/s16_live_test.py --mode nomem
python3 -B emulation/s16_live_test.py --mode corrupt
python3 -B emulation/s16_gallery.py
python3 -B emulation/s16_index.py
python3 -B emulation/s16_yuv.py
python3 -B emulation/s16_yuv.py --missing
python3 -B private/organization/s15_real_diagnose.py --number 3089
python3 -B private/organization/s15_real_diagnose.py --number 3086 --deny-pin
```

this software is based in part on the work of the Independent JPEG Group
