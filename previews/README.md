# 700D 离线预览

[工程首页](../index.html) · [S39 仿真](../emulation/README.md) · [离线暗房](../design/film-lab/index.html)

克隆后直接打开各版本的 index.html。仓库保留 S8、S9、S10 和 S24 的仿真界面。更早的预览、设计选型稿与海报仅在开发机留存。

[S24 机内画面](s24/README.md) · [S24 试拍指南](../docs/studio-s24.md)

**用 S10 快调**　[三套主题和 48 张仿真画面](s10/index.html)。Q 开面板，方向键选格，方括号或鼠标滚轮预选。待机四向键可直达。另见[胶片暗房](../design/film-lab/index.html)。

**看 S9 实际绘制**　[逐档试光圈](s9/index.html) · [Q 和方向键设计稿](../design/popup-concepts/index.html)。

**看三款仪表**，打开 [S8 仪表预览](s8/index.html)。按 **A、C、E** 切换主题，按 **↑ ↓** 切换镜头参数。按 **[** 或 **]** 进入 C 的换卷预览。点机背屏幕可放大，点「720 × 480 原图」可看对应的仿真截图。

**试菜单和拨轮**，打开 [S6 交互预览](s6/index.html)。按 **Del → Enter** 进入胶片栏目，滚动鼠标换卷，按 **Q** 切换展架和列表，按 **← →** 切换栏目。要试实时取景，从待机页按 **V**，长按 **Enter** 约半秒，再用滚轮选片。按 **Enter** 保留，按 **Esc** 取消。

用 Chrome 或 Edge 双击打开各版本的 `index.html` 即可。复制到其他电脑时请带上对应的整个版本目录。网页仅在浏览器内运行，操作不会写卡或修改相机。要运行固件，请看[整机仿真说明](../emulation/README.md)。

## 版本索引

| 入口 | 适合查看 | 操作指南 |
| --- | --- | --- |
| [S10](s10/index.html) | 仿真截图切换 | [操作说明](../README.md) |
| [S9](s9/index.html) | 21 组光圈与快捷入口 | [当前操作说明](../README.md) |
| [S8](s8/index.html) | 曜黑光圈、柯达暗房、冰蓝航迹的仿真截图 | [仪表与截图](s8/README.md) |
| [S6](s6/index.html) | 实时取景选片、PLAY 预览、长按 SET | [按键与操作](s6/README.md) |
| [S5](s5/index.html) | 菜单内的展架和列表、主拨轮换卷 | [按键与操作](s5/README.md) |
| [S4](s4/index.html) | 早期分类展架与六行列表 | [按键与操作](s4/README.md) |
| [S3](s3/index.html) | 十款胶片配方、最初的取景试色 | [按键与操作](s3/README.md) |
| [S2](s2/index.html) | 初版 Studio 快捷页、湖景试色、拍摄计算 | [按键与操作](s2/README.md) |
| [ZH1](zh1/index.html) | 经典魔灯菜单和中英切换 | [按键与操作](zh1/README.md) |

S7 沿用 S6 的交互预览。各版本只演示当时的功能，早期的按键定义有差异。另有[五款仪表概念稿](../design/dashboard-concepts/index.html)，该页面使用 [S6 的机背图](s6/body.svg)。

## 维护和验证

在项目根目录运行以下命令可检查离线资源和按键交互。需要 Python、Playwright 和本机 Google Chrome。默认检查不更新截图。

```powershell
python previews/s8/check.py
python previews/s6/check.py
```

其他版本也可运行各自的 `check.py`。ZH1 至 S6 的 `refresh.py` 从项目根目录的 `firmware/` 同步字形和标签。S3 另读 `build/s3-art/`，S4 至 S6 另读 `build/s4-art/`。刷新会替换本地生成文件，日常查看无需执行。S8 使用[单独的截图刷新流程](s8/README.md#更新仿真截图)。
