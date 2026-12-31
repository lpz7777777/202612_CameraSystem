# 700D 模拟器的白平衡偏移测试

Studio 使用独立的 QEMU-EOS 副本。原版已经处理照片风格（`PROP_PICTURE_STYLE`），但对 700D 发出的两条白平衡偏移设置请求没有回应。固件等不到属性回报，会显示「未确认生效」。

[补丁](700D-wb-shift.patch)只改副本中的 `hw/eos/mpu_spells/700D.h`。沿用上游处理白平衡模式的方式，将下列请求中的数值原样回传给佳能软件。偏移按有符号的单字节传递。

| 机身属性 | MPU 指令 | 含义 |
| --- | --- | --- |
| `PROP_WBS_GM` | `01 10` | 绿与洋红 |
| `PROP_WBS_BA` | `01 11` | 蓝与琥珀 |

**这项模拟只验证操作流程和属性回读。** 模拟器没有实现真实传感器、JPEG 成像、硬件响应时序或断电保存。不能用它判断配方的实际色彩、实机触摸或实机稳定性。

## 本机重新构建

在本机 Ubuntu 24.04 WSL 的项目根目录运行。沿用已准备好的 `~/ml700d-qemu/env.sh`、`local/`、`build/` 和 [QEMU-EOS 4b667a1 源码](https://github.com/reticulatedpines/qemu-eos/tree/4b667a1d3c08ab7a55835d15ddbd884fa754946d)。构建过程不需要相机 ROM 或 SD 卡。

```sh
bash emulation/build-studio-qemu.sh
```

[构建脚本](build-studio-qemu.sh)首次运行时复制源码并应用补丁。重复执行时检查副本已经包含补丁，再做增量编译。产物位于 `~/ml700d-qemu/build-studio/arm-softmmu/qemu-system-arm`。脚本核对原版可执行文件的 SHA-256，其他构建仍使用原版。

## 用 S8 检查两轴偏移

按[本机仿真指南](README.md)准备本机备份及 S8 包。双击 [Start-Film.cmd](Start-Film.cmd)，或在 WSL 项目根目录运行下列命令。

```sh
python3 -B emulation/run.py --build s8 --gallery
```

1. 等待进入「胶片」页，在「全部」分类按 **Q** 切换到列表。方括号模拟主拨轮，左右方向键会切换栏目。
2. 选择 **Kodak Gold 200**，用空格应用。列表的目标值应为标准照片风格、A4、另一轴为 0。
3. 按 `]` 选 **Kodak Portra 400** 并按空格。目标值为人像照片风格、A3、M1。检查选中标记及是否出现「未确认生效」。单靠列表显示的配方值无法确认机身已接受设置。
4. 在「全部」末项选择「恢复原设置」并按空格。按 **Delete** 返回待机，检查配方已解除，最后按 **F10** 退出。虚拟卡随会话结束丢弃。

自动回归可使用 [Test-700D.cmd](Test-700D.cmd)。如需在仪表上比较卷身，可运行 `python3 -B emulation/s8_menu_test.py`，它会检查主题 C 的原设置、Gold 和 Portra 三幅画面是否不同。

## S2 首次验证记录

当时使用 [Start-S2.cmd](versions/Start-S2.cmd) 对应的 `--build studio` 构建。8 个配方逐项应用后均显示选中圆点，恢复后待机画面与首次启动截图一致。从「纸上晴日」直接恢复时，标准照片风格下的 A3、M1 两个非零偏移均回到初始零值。
