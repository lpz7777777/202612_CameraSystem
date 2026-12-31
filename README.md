# Studio 700D

为 **Canon EOS 700D · 佳能固件 1.1.5** 开发的 Magic Lantern 扩展。支持简体中文、三套拍摄仪表、十款胶片、机内 JPEG 显影与 Windows USB 联机调试。通过 SD 卡加载，保留佳能原生回放。

[构建 S39](docs/BUILD.md) · [实机验证](docs/studio-s39.md) · [版本索引](docs/versions.md) · [下一步](docs/studio-next.md)

| 曜黑光圈 | 柯达暗房 | 冰蓝航迹 |
|:---:|:---:|:---:|
| ![曜黑光圈](previews/s10/screens/A-home.png) | ![柯达暗房](previews/s10/screens/C-home.png) | ![冰蓝航迹](previews/s10/screens/E-home.png) |

上图来自 S10 的虚拟机身，展示三种界面风格。克隆后双击根目录的 [index.html](index.html)，可在浏览器查找文件、试用快调面板和离线暗房。暗房直接导入本地图片，无需连接相机。

## S39 实测

日常显影采用新版软件 JPEG 和调色内核。实机用一张照片的 5184 × 56 像素图带验证了 DIGIC 5 解码、十款机内调色和硬件重编码。整图硬件路径尚未启用。S39 两张测试照片显影平均 49.665 秒，S38.1 两张平均 46.358 秒。两组曝光与读写耗时不同，尚未证实日常提速。详见 [测试条件、画质和限制](docs/studio-s39.md)。[分阶段计时图](docs/s39-report.html)可下载后在本地打开。

## 从哪里开始

| 目标 | 入口 |
|---|---|
| 了解相机操作与历史版本 | [使用说明](docs/README.md) · [操作笔记](docs/legacy-guide.md) · [旧版档案](docs/history/README.md) |
| 在电脑上看界面和试色 | [快调预览](previews/s10/index.html) · [屏幕图集](previews/s24/README.md) · [胶片暗房](design/film-lab/README.md) |
| 编译和核对固件 | [准备工具链](docs/BUILD.md) · [构建入口](tools/build.sh) · [87 项发布清单](firmware/s39/release.sha256) |
| 修改机身逻辑 | [S39 源码](firmware/s39/README.md) · [各版本依赖](firmware/README.md) · [脚本](scripts/README.md) |
| 仿真和真机调试 | [QEMU](emulation/README.md) · [Studio Link](studio-link/README.md) |
| 研究显影性能 | [分带解码](research/s39/decode/README.md) · [编码与重组](research/s39/encode/README.md) · [内核对照](research/s39/kernel/README.md) |

## 构建与使用边界

1. 按 [构建指南](docs/BUILD.md) 准备 Ubuntu、交叉工具链和固定版本的魔灯源码。构建无需机身 ROM。
2. 从仓库根目录运行 `bash tools/build.sh s39`，再用 `cmp firmware/s39/release.sha256 build/700D.115-s39.sha256` 核对清单。旧版本目录参与分层构建，请保留。
3. 在相机上试用前备份整张卡。机内显影会写入新拍照片，包含 JPEG 和 CR2 预览。测试时使用可恢复的卡，等待写入结束再关机。启用长期 Upload+ 或 Test+ 时只连接可信电脑。

仓库仅存源码、配方、必要的构建素材、仿真界面和说明。个人照片、机身 ROM、佳能升级包、设备备份、原始运行日志和完整构建产物都留在开发机。历史文档里的 `private/`、`build/700D.*` 和设计图集链接指向本机材料。完整仿真及实拍复核还需自备相应文件。

## 来源与许可

Magic Lantern 衍生代码与中文补丁的许可见 [GNU GPL v2](COPYING) 和 [来源说明](firmware/NOTICE.md)。字体、JPEG 库及其他第三方材料保留各自的声明。This software is based in part on the work of the Independent JPEG Group. [IJG 许可与改动](firmware/s11/jpeg/README.md)。
