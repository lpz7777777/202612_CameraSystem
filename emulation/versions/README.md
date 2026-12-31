# 历史版本仿真入口

[返回当前 S28 仿真指南](../README.md)

S10～S23（含 S15a）保留命令行入口。例如在 WSL 项目根目录运行 `python3 -B emulation/run.py --build s22 --test` 可回归第一阶段。将 s22 换为 s23 可运行本次更新前的程序。使用 `--gallery` 代替 `--test` 可直达胶片页。版本对应的使用说明见[历史索引](../../docs/history/README.md)。

以下脚本从上一级的 [run.py](../run.py) 启动。每次都会新建临时虚拟卡。各版本的菜单和按键以当时的构建为准。

| 版本 | 拍照待机 | 直达胶片 | 无窗口检查 | 命令行 `--build` |
| --- | --- | --- | --- | --- |
| S9 | [Start-S9](Start-S9.cmd) | [Start-Film-S9](Start-Film-S9.cmd) | [Test-S9](Test-S9.cmd) | s9 |
| S8 | [Start-S8](Start-S8.cmd) | [Start-Film-S8](Start-Film-S8.cmd) | [Test-S8](Test-S8.cmd) | `s8` |
| S7 | [Start-S7](Start-S7.cmd) | [Start-Film-S7](Start-Film-S7.cmd) | [Test-S7](Test-S7.cmd) | `s7` |
| S6 | [Start-S6](Start-S6.cmd) | [Start-Film-S6](Start-Film-S6.cmd) | [Test-S6](Test-S6.cmd) | `s6` |
| S5 | [Start-S5](Start-S5.cmd) | [Start-Film-S5](Start-Film-S5.cmd) | [Test-S5](Test-S5.cmd) | `s5` |
| S4 | [Start-S4](Start-S4.cmd) | [Start-Film-S4](Start-Film-S4.cmd) | [Test-S4](Test-S4.cmd) | `s4` |
| S3 | [Start-S3](Start-S3.cmd) | — | [Test-S3](Test-S3.cmd) | `s3` |
| S2 | [Start-S2](Start-S2.cmd) | — | [Test-S2](Test-S2.cmd) | `studio` |
| ZH1 | [Start-ZH1](Start-ZH1.cmd) | — | [Test-ZH1](Test-ZH1.cmd) | `zh` |

ZH1 使用原版 QEMU，全新配置从帮助页开始，向左三次进入偏好设置。为兼容旧的自动化流程，直接运行 `run.py` 而省略 `--build` 仍会启动 ZH1。S2 起使用支持[白平衡偏移回读](../700D-wb-shift.md)的 QEMU 副本。

## 历史回归测试

在 WSL 的项目根目录选用下列命令。带 `--saved` 的测试会从 `private/settings/<版本>/` 复制本地配置快照，例如 `private/settings/s7/`。

```sh
python3 -B emulation/run.py --build s7
python3 -B emulation/run.py --build s7 --test
python3 -B emulation/film_transition.py --build s7 --repeat 2
python3 -B emulation/film_transition.py --build s7 --av --saved --repeat 2
python3 -B emulation/s6_av.py --build s7 --saved
python3 -B emulation/s5_reboot.py --build s7 --missing-art
python3 -B emulation/run.py --build s6
python3 -B emulation/run.py --build s6 --test
python3 -B emulation/s6_av.py --saved
python3 -B emulation/s6_dashboard_test.py --save
python3 -B emulation/s5_reboot.py --build s6 --missing-art
python3 -B emulation/run.py --build s5
python3 -B emulation/run.py --build s5 --test
python3 -B emulation/s5_reboot.py --missing-art
python3 -B emulation/run.py --build s4
python3 -B emulation/run.py --build s4 --test
python3 -B emulation/s4_reboot.py --missing-art
python3 -B emulation/run.py --build s3
python3 -B emulation/run.py --build s3 --test
python3 -B emulation/s3_reboot.py
python3 -B emulation/run.py --build studio
python3 -B emulation/run.py --build studio --test
python3 -B emulation/run.py
python3 -B emulation/run.py --test
python3 -B emulation/run.py --build original --test
python3 -B emulation/run.py --build debug --test
python3 -B emulation/test_reboot.py
```

[test_reboot.py](../test_reboot.py) 在同一张临时卡上重启 ZH1，检查中文、英文、再切回中文的保存过程。每次正常关机后读取 `MAGIC.CFG`，完成后保留截图并释放临时镜像。

`original` 读取 `vendor/ml-original/`。`debug` 读取 `private/qemu-only/`，使用 `CONFIG_QEMU=y`，**禁止复制到相机卡**。`--probe` 使用一次性空白虚拟闪存复现早期启动问题。退出码 2 表示触发资源断言，3 表示缺少串行闪存备份，两种情况都未通过测试。
