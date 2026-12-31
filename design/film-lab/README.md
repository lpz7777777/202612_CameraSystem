# 700D 胶片暗房

用新版 Chrome 或 Edge 双击打开 [index.html](index.html)。页面在电脑上离线运行，无需安装依赖或启动服务。程序不连接相机，不读写固件，也不会上传照片。相机上的实时取景、JPEG 和 CR2 都不会随网页操作改变。

## 直接使用十卷默认 LUT

点下方胶片，再点「导出 LUT」即可获得本卷的默认 `.cube`，无须先加载照片。要一次生成十款，在本目录运行 `node export.cjs`。使用说明和校验清单位于新生成的 `Studio-700D-LUTs` 目录，打包方法见文末。

## 如何试色

1. 点击「打开照片试色」或顶部的「打开照片」选择自己的照片。源码不包含私人样片。左边显示原图，右边显示当前卷的进阶显影，拖动分界线比较。双击照片放大，再拖动查看局部。按 Esc 恢复。
2. 点下方色标或按键盘左右键换卷。键盘焦点在滑杆或分界线上时，方向键调整当前控件。每卷独立保留修改，刷新页面恢复默认。
3. 试试选 800T，将光晕从 0 拉到 100，观察树梢与天空的交界。选 Tri-X 后放大天空，开关「胶片质感」比较颗粒。点明暗曲线的节点并上下拖动，双击图表恢复节点。灰色是输入直方图，黄线是当前明暗响应。点阴影或高光色块可选色，点数值恢复该行默认值。
4. 「打开照片」支持本地 JPG、PNG、WebP。此时左边是所选照片，右边直接叠加进阶处理，不会另外模拟机身白平衡和照片风格。用相应基础配方拍摄的 sRGB JPEG 可更接近样片流程。点「移除照片」可回到空白页。原工程带有样片时，点「返回红楼样片」恢复样片浏览。
5. 「保存 JPG」导出完整的进阶画面，无分界线、缩放或原片 EXIF。透明背景铺黑，长边上限 2400 像素。样片默认长边为 1500 像素。原文件保持不变。

## 颜色与质感

「导出 LUT」按当前卷和调参生成标准 33³ `.cube`，含 35,937 组归一化 RGB 数据，红色索引变化最快，参见 [Adobe Cube LUT Specification 1.0 §7.1 存档](https://kono.phpage.fr/images/a/a1/Adobe-cube-lut-specification-1.0.pdf#page=9)。请在后期软件中选择与输入相同的 sRGB 显示空间，先做基础显影，再应用一次 LUT。直接套到 Log、线性 RAW 或已进阶处理的 JPG 上会改变效果。

- **明暗曲线**用九个等间隔节点和单调三次插值。阴影、高光亮度另有独立调整。
- **分色与映射**按亮度对暗部和亮部着色，按红、黄、绿、青、蓝、洋红六个色相区平滑调整 RGB。Tri-X 默认使用黑白通道混合。页面和导出使用同一份 LUT 算法，页面通过四面体插值取色。
- **胶片质感**在 LUT 之后叠加。颗粒用固定种子与亮度权重生成，光晕用双尺度模糊提取高亮边缘，锐度用局部亮度差控制。这三项依赖像素位置或邻域，无法保存在逐像素 LUT 中。想比较其他软件应用 LUT 的结果，先关闭「胶片质感」。其他软件的插值、色彩管理和压缩也可能产生小幅差异。

## 风格依据

下列链接是各厂家对胶片的介绍或数据表。各卷具体曲线、色偏、颗粒和光晕数值是为试色设计的近似值，未经实拍色卡、底片冲洗和扫描比对。所有设置见 [recipes.js](recipes.js)。

| 厂家资料 | 本版对照时值得看的部分 |
| --- | --- |
| [Kodak Gold 200](https://www.kodak.com/en/still-film/product/consumer/gold-200-film/) | 高光偏蜜黄，树影稍提亮 |
| [Kodak Portra 400](https://imaging.kodakalaris.com/sites/default/files/files/resources/e4050_portra_400.pdf#page=1) | 肤色偏淡玫瑰，亮部柔和 |
| [Kodak Ektar 100](https://www.kodak.com/en/still-film/product/professional/ektar-100-film/) | 红色更饱满，细节锐利，低颗粒 |
| [Kodak UltraMax 400](https://www.kodak.com/en/still-film/product/consumer/ultramax-400-film/) | 暖橙中间调与澄蓝天空 |
| [Kodak Ektachrome E100](https://www.kodak.com/en/still-film/product/professional/ektachrome-e100-film/) | 冷白高光和细灰阶 |
| [Fujicolor C200](https://asset.fujifilm.com/master/emea/files/2020-10/98c3d5087c253f51c132a5d46059f131/films_c200_datasheet_01.pdf#page=1) | 薄荷绿暗部配杏色亮部 |
| [Fujicolor Superia X-TRA 400](https://asset.fujifilm.com/www/us/files/2025-06/8abba3dd9d004f44d1e9c7fdbdf5c520/films_superia-xtra400_datasheet_01.pdf#page=1) | 青绿树影与浅洋红高光 |
| [Fujichrome Velvia 50](https://www.fujifilm.com/us/en/business/professional-photography/film/velvia-50) | 深蓝、浓绿及较陡的曲线 |
| [CineStill 800T](https://cinestillfilm.com/collections/800t-filmfamily/products/800tungsten-high-speed-color-film-120-format-retail) | 偏蓝暗部，点光源边缘暖红光晕 |
| [Kodak Tri-X 400](https://www.kodak.com/en/still-film/product/professional/tri-x-400-film/) | 强反差黑白和粗颗粒 |

## 开发与复验

[engine.js](engine.js) 负责曲线、LUT、插值、空间处理和导出。[lab.js](lab.js) 用浏览器 Worker 在后台完成显影，换图时重算纹理场，拖动滑杆时合并过期任务。浏览器按 8 位 sRGB 处理输入。建议保留原始 CR2，用于后续高位深显影。

[labels.js](labels.js) 保存来自 [stocks.json](../../firmware/s3/stocks.json) 的十款胶片名称、色标和基础拍摄参数。配方导出与试色不依赖样片。页面会尝试读取同目录的可选 `samples.js`，未提供时开发者工具可能显示该本地文件缺失，正常进入导入页。

原工作区可用 [pack.cjs](pack.cjs) 从相邻 Studio-700D 工程中的本机预览重新封装 `samples.js`。该文件含原始 JPEG 数据，请留在本机。加载样片时，左侧为对应的基础显影，右侧为进阶处理。若本机还有 `Studio-700D-all/compare` 内的原始参考图，可点「对照参考显影」切换左图。

在本目录运行 `node check.cjs` 可验证十卷、曲线单调性、全关逐字节还原、灰度、锐度、光晕、颗粒和 LUT 行序。安装好 Playwright 与 Chrome 后，运行 `python -X utf8 -B check.py 你的照片.jpg` 可离线检查导出、用户照片、面板操作、十种窗口宽度及网络请求。使用有彩色细节、长边至少 2400 像素的测试照片。原工作区可省略照片参数。

需要重新发布整套默认配方时，在本目录用 PowerShell 运行下列命令。[export.cjs](export.cjs) 复用页面的默认参数与导出函数，更新 `Studio-700D-LUTs` 中的十款 LUT、使用说明和校验清单。打包时只收录清单列出的文件和清单本身。

```powershell
node export.cjs
if ($LASTEXITCODE -ne 0) { throw "LUT 生成失败" }
$lutNames = @(Get-Content -LiteralPath 'Studio-700D-LUTs/SHA256SUMS.txt' | ForEach-Object { Join-Path 'Studio-700D-LUTs' $_.Substring(66) })
$lutNames += 'Studio-700D-LUTs/SHA256SUMS.txt'
Compress-Archive -LiteralPath $lutNames -CompressionLevel Optimal -DestinationPath 'Studio-700D-LUTs.zip' -Force
```
