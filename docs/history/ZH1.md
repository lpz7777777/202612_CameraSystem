# 历史版本 · ZH1 · 语言切换

[项目首页](../../README.md) · **ZH1** · [S2](S2.md) · [S3](S3.md) · [S4](S4.md) · [S5](S5.md) · [S6](S6.md) · [S7](S7.md) · [各版仿真入口](../../emulation/versions/README.md)

> 本页记录 ZH1 交付时的按键、验证结果和回退文件。实际卡上版本以最近一次更新为准。文中的命令均从项目根目录运行。

适用 **Canon EOS 700D 1.1.5**。**700D.115-ZH1** 已经实机验证。这个版本只更改魔灯的显示语言，佳能原厂界面继续使用机身自己的设置。无需再次运行安装器或任何 `.FIR` 文件。

## 先在电脑上看

| 入口 | 能做什么 |
| --- | --- |
| [离线机背预览](../../previews/zh1/index.html) | 用浏览器打开。直接点 **SET** 切换中英文，点右上角重置箭头看开机过程。只演示部分菜单和示例参数。 |
| [启动虚拟 700D](../../emulation/versions/Start-ZH1.cmd) | 在本机双击，等待 M 档待机，按 **Delete** 打开魔灯。出现提示时按 **→**，从帮助页按 **←** 三次到扳手页，空格切换语言，F10 退出。 |
| [自动按键和截图测试](../../emulation/versions/Test-ZH1.cmd) | 在后台启动同一份中文程序，验证菜单变化，并在本机保留截图。详见[仿真说明](../../emulation/README.md)。 |

仿真使用本地相机备份和临时虚拟卡，无需插入实体卡。普通启动器每次重置虚拟卡。首次启动可能短暂显示镜头提示或灰色网格，请等它自动切换。

**QEMU 实际输出**　[开机待机](../../private/screens/zh1/01-start.png) · [模块页](../../private/screens/zh1/02-modules.png) · [中文版](../../private/screens/zh1/03-chinese.png) · [切到英文](../../private/screens/zh1/04-english.png) · [配置选项](../../private/screens/zh1/05-config.png) · [原版对照](../../private/screens/zh1/06-original.png)

![虚拟 700D 上的中文偏好设置](../../private/screens/zh1/03-chinese.png)

## 在相机上切换语言

1. 从电脑安全弹出卡，待相机关机后插入。调至拍照 M 档，正常开机。等待拍摄信息页显示，按机背的 **垃圾桶键**。
2. 如果出现魔灯开发版提示，阅读后按方向键继续。上次配置停留在「模块」页，若看到该页，向左一次即可进入扳手图标的「偏好设置」。
3. 选第一行 **显示语言 / Language**，按 **SET** 在简体中文和 English 间切换。再按垃圾桶键退出。保留默认的自动保存配置，正常关机并等读写指示灯熄灭。

建议先确认菜单、语言切换、重启记忆，再试拍一张并回放。使用者已验证 ZH1 正常。仿真验证了启动和菜单，镜头、传感器、触控、写卡速度和长时间运行仍需单独验证。部分模块说明、带动态参数的文案和帮助会保留英文。此前用于导出的 `sf_dump.mo` 已保留，处于关闭状态。

## 恢复到写卡前的魔灯

临时跳过魔灯可在当前默认配置下按住 **SET** 再开机。也可关机后换用普通的非魔灯启动卡。若需恢复为之前验证过的魔灯版本，请使用本机[原版回退包](../../private/rollback/restore-700D-20261220/)。

1. 关机，等指示灯熄灭后取出卡，用读卡器连接电脑。
2. 将回退包里的 `ML/modules/` 合并到卡的同名目录，替换其中的 18 个原版模块和 `700D_115.sym`。最后把回退包里的 `autoexec.bin` 覆盖到卡根目录。请保持启动文件和模块为同一套版本。
3. 安全弹出再试机。保留卡上其他文件，原版会忽略新增的语言包与许可。无需格式化、重装或覆盖个人配置。

回退包只含本次替换前的 20 个文件。[完整魔灯备份](../../private/backups/before-zh-20261220-203901/) 另含原有设置、脚本、日志和安装器。备份不含照片。[写卡前校验清单](../../private/backups/before-zh-20261220-203901.json)和[本次写入清单](../../private/backups/before-zh-20261220-203901-verified.json)均包含 SHA-256。

## 继续开发

| 位置 | 用途 |
| --- | --- |
| [firmware/labels.txt](../../firmware/labels.txt) | 用 `英文原文\|中文译文` 添加或覆盖完整词条。新字超出现有字库时，打包会列出缺字。 |
| [firmware/overlay/src/](../../firmware/overlay/src/) | 语言选择、字库加载、UTF-8 测宽和绘制。只翻译显示文字，保留脚本使用的英文菜单名。 |
| [firmware/patches/](../../firmware/patches/) | 接入魔灯菜单、字体和显示函数的补丁。[来源与许可](../../firmware/NOTICE.md) |
| [tools/](../../tools/) | 交叉编译、生成语言包及运行 ARM 测试。 |
| [build/700D.115-zh/](../../build/700D.115-zh/) | 实机用的启动文件、模块和语言包。没有安装程序。 |
| [vendor/](../../vendor/) | 原厂包、原版魔灯和固定版本的魔灯源码归档。 |
| [scripts/examples/](../../scripts/examples/) | Lua 示例。[初装与开发指南](../EOS-700D-Magic-Lantern.md) |
| [private/](../../private/) | 设备数据、回退包、仿真截图和调试构建。仅限本机，勿分享或纳入版本控制。 |

以下命令在本机 Ubuntu WSL 的项目根目录执行。编译脚本在 `~/ml700d-work/` 的独立目录解包、打补丁、编译，不写实体卡。编译成功后会更新本地 `build/700D.115-zh/`。**不要把 `private/qemu-only/` 的调试构建放到相机上。**

```bash
source ~/ml700d-work/env.sh
bash tools/build.sh camera
python3 -B tools/arm_test.py
python3 -B emulation/run.py --build zh --test
python3 -B emulation/test_reboot.py
```

只改译文时，可先运行 `python3 -B tools/pack_language.py build/test/zh_cn.bin` 检查词条和字形，再用 `python3 -B previews/zh1/refresh.py` 更新浏览器演示。要在 QEMU 中看到改动，还要把语言包生成到 `build/700D.115-zh/ML/data/zh_cn.bin` 或重新构建。

## 本次验证

- ARM 测试逐项检查了 1,845 条词典映射、字宽、裁切、菜单切换、配置读取和五种缺失或损坏的语言包。语言包不可用时回退英文。
- 原版和实机版都在 QEMU 中启动。实机版切换中英文后能进入配置子菜单。单独用同一张临时虚拟卡连续开关机三次，确认[英文重启](../../private/screens/zh1/07-reboot-en.png)及[恢复中文后重启](../../private/screens/zh1/08-reboot-zh.png)均能保留设置。
- 写卡前校验 58 个原文件，替换 20 个文件并新增中文资源及两份许可。回读核对了构建中的全部 54 个文件。原有配置和其他魔灯文件保持不变。`DCIM` 中 182 个文件的路径、大小及修改时间前后一致，未逐张计算照片哈希。
- 本次实机版 `autoexec.bin` 的 SHA-256 为 `2e31f5ef96c7b79be33c9a33d6a34b05690e0be87e5fbfb7d920a379fe66582b`。重新编译会改变构建时间等元数据。
