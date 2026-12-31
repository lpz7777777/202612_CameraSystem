# S8 三款拍摄仪表

打开 [index.html](index.html)，按 **1、2、3** 或 **A、C、E** 选主题。点击预览中的机背屏幕或按 **F** 放大，按 **Esc** 回到机背。

| [A 曜黑光圈](screens/A.png) | [C 柯达暗房](screens/C.png) | [E 冰蓝航迹](screens/E.png) |
| --- | --- | --- |
| ![A 曜黑光圈](screens/A.png) | ![C 柯达暗房](screens/C.png) | ![E 冰蓝航迹](screens/E.png) |

- **↑ ↓** 切换 F1.4、F2.8、F5.6、F16 四组参数。每组使用 Kodak Gold 200，快门和 ISO 随样例变化。
- **[ ]** 或下拉框切换十款胶片，画面自动转到 C 的 F2.8。再次选择镜头参数会回到 Gold 200。
- 机身上先把「拍摄仪表」设为「现代」，再打开「偏好设置 → 仪表主题」，按 **SET** 进入，转拨轮选择，再按 **SET** 确认。

网页按选择载入 [screens](screens/) 中的 720 × 480 仿真截图，镜头和曝光参数来自测试输入。若要练习按键、展开胶片菜单或模拟实时取景，请打开 [S6 交互预览](../s6/index.html)。

## 更新仿真截图

先按[仿真说明](../../emulation/README.md)准备好本地环境，在 WSL 的项目根目录运行 `python3 -B emulation/s8_dashboard_test.py --save`。新截图会保存到 `private/emulation/s8-dashboard-…`。确认测试通过后，用脚本打印的截图目录替换下方命令中的历史归档路径。若要恢复现有的 S8 示例图，可直接在项目根目录用 PowerShell 运行以下命令。

```powershell
python previews/s8/refresh.py private/emulation/archive/s8/s8-dashboard-pn_ixrwy
python previews/s8/check.py
```

第一条命令核对 22 个 PNG 的文件头和尺寸后覆盖 `screens/` 中的同名文件。第二条命令用本机 Chrome 和 Python Playwright 验证三个主题、四组参数、十款胶片和原图链接。只检查网页时运行第二条即可。
