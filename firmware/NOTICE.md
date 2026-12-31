# 700D.115-ZH1 和 Studio S2 至 S8 的源码和许可

[S8](s8/) 新增曜黑光圈、柯达暗房和冰蓝航迹三款仪表。[资源生成脚本](../tools/s8_assets.py) 调用[光圈绘制](../tools/s8_iris.py)和[胶卷绘制](../tools/s8_rolls.py)生成仪表图块及索引。数字字形使用 DejaVu Sans Bold，许可与署名见 [DejaVu.txt](s8/DejaVu.txt)。S8 构建会将该文件复制到 `ML/fonts/DejaVu.txt`，原始字体文件和设计参考图留在开发机。

[S7](s7/film-transition.patch) 修正胶片栏目切换，沿用 [S6](s6/) 的仪表刷新、实时取景控制、胶片引擎和语言资源。各版本依赖见[开发目录](README.md)。

[S5](s5/menu.patch) 复用 S4 的胶卷资源、照片风格和原魔灯菜单导航，更新了胶卷页的按键分工、显示位置和中英文操作提示。S4 源码及素材仍保留在原处，构建 S5 时在临时源码副本上应用差异补丁。

[S4](s4/) 使用 S3 的仪表、取景控制和十款配方。胶卷、展架灯光、片头和标题用 [s4_art.py](../tools/s4_art.py) 按照用户提供的视觉参考独立绘制，预先转换为相机调色板和压缩图块。程序只打包渲染后的图形。未将参考照片、手稿、水印或系统字体文件加入固件。

[S3](s3/) 在 S2 基础上更新了仪表、拍照实时取景控制和十款胶片配方。胶卷插图由 [s3_art.py](../tools/s3_art.py) 离线生成，仅包含绘制后的像素。品牌和型号用于说明模拟对象，均归各自权利人所有。参数参考、调整和局限见[配方说明](../docs/film-s3.md)。

Studio 增加了 [菜单和拍摄仪表](studio/src/)、拍摄计算器及八款原创配方，保留 ZH1 原始构建入口。新增汉字由 [studio_glyphs.py](../tools/studio_glyphs.py) 从 [Fusion Pixel 12px Proportional SC 5.3.1](https://www.npmjs.com/package/@fontsource/fusion-pixel-12px-proportional-sc/v/5.3.1) 生成。原始字体压缩包位于本机 `vendor/fusion-pixel-sc-5.3.1.tgz`，仅使用其中需要的字形。字体许可见 [OFL](assets/FusionPixel-OFL.txt)。脚本需要 Python、fontTools 和 Pillow。

本项目为 Canon EOS 700D 1.1.5 单独构建。中文版以 [Magic Lantern 2025_release_01 的源码](https://github.com/reticulatedpines/magiclantern_simplified/tree/ed3e7c0dfacfdeaf3349dee73edf9e3621217462) 为基础，保留原作者的著作权声明。原版归档存放在本机 `vendor/magiclantern-ed3e7c0df.tar.gz`，构建前由 [build.sh](../tools/build.sh) 校验 SHA-256。

中文词条、基础字形包和部分实现来自 LANMIN 维护的 [pansy2000/magiclantern_zh-cn](https://github.com/pansy2000/magiclantern_zh-cn/tree/dde6491804fef9075889d22d9b70069dc097367f)。[assets/zh_cn.txt](assets/zh_cn.txt) 和 `assets/zh_cn.bin` 保留该版本的原始数据。字体加载、译文查找和字形绘制参考了该分支的 `src/rbf_font.c`、`src/bmp.c` 和 `src/menu.c`。

本地修改包括 [700D 语言补丁](patches/700D-language.patch)、[语言菜单](overlay/src/zh_menu.inc)、[语言包校验和查找](overlay/src/zh_pack.inc)、[位图绘制](overlay/src/zh_render.inc)、[新增词条](labels.txt)及[打包工具](../tools/pack_language.py)。魔灯代码、衍生修改及译文遵循 [GNU GPL v2](assets/COPYING)。

点阵字形来自 TakWolf 的 [Fusion Pixel Font](https://github.com/TakWolf/fusion-pixel-font)，Copyright © 2022 TakWolf，适用 [SIL Open Font License 1.1](assets/FusionPixel-OFL.txt)。构建时把两份许可分别复制到 `ML/COPYING` 和 `ML/fonts/OFL.txt`。

ROM、串行闪存、照片、个人设置与佳能原厂升级包不属于本项目的开源代码。请将 `private/` 和 `vendor/` 留在本机。仿真器来源和版本见[仿真说明](../emulation/README.md)。
