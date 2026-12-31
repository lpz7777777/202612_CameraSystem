# EOS 700D 魔灯安装与开发指南

> 本机已完成 1.1.5 和魔灯安装。当前中文版的用法、仿真和回退步骤见[项目首页](../README.md)。下方的初装步骤只供以后查阅，无需在现有卡上重复操作。继续开发请从[本地源码](../firmware/README.md)、[构建工具](../tools/README.md)和[整机仿真](../emulation/README.md)开始。

核对日期为 2026 年 12 月 20 日。适用机身为 Canon EOS 700D，又名 Rebel T5i 或 Kiss X7i。**70D、750D 和 650D 的包均不能混用。**

建议用 **佳能原厂 1.1.5 + Magic Lantern 主线 `700D.115`**。这个组合适合兼顾拍照、视频和自己写功能。保留一张普通拍摄卡，另用一张卡装魔灯。若只有一张空卡，也可以在确认原厂升级成功后，重新格式化这张卡再装魔灯。

## 先分清两次「固件更新」

| 阶段 | 从哪里获取 | 卡根目录要看到什么 | 何时可以继续 |
| --- | --- | --- | --- |
| ① 佳能原厂升级 | [佳能香港 1.1.5，Windows](https://hk.canon/zh_HK/support/0400270302) · [佳能中国同名包](https://www.canon.com.cn/supports/download/simsdetail/0400270305.html?channel=1&modelId=96) | 只有一个更新文件 `CCF14115.FIR`，大小为 17,681,104 字节 | 重启后菜单显示 **1.1.5**，拍摄和回放正常 |
| ② 安装魔灯 | [Magic Lantern 项目下载页](https://www.magiclantern.fm/downloads.html)，选 **700D / 1.1.5** 通用包 | `ML-SETUP.FIR`、`autoexec.bin`、`ML/` 及同包其他文件 | 安装器确认成功，按提示重启后可打开 ML 菜单 |

**不要把两个阶段的 `.FIR` 放在同一张卡上同时操作。** 第一阶段写入佳能原厂固件。第二阶段会更改机身的持久启动标志，并将卡设为可启动，今后从卡上加载魔灯。魔灯属于第三方软件，存在死机、丢失数据及损坏相机的风险。换回普通卡可暂时停用魔灯，机身启动标志仍然保留。

## ① 从 1.1.3 或更早版本升到 1.1.5

[佳能香港](https://hk.canon/zh_HK/support/0400270302)及[佳能英文说明](https://my.canon/en/support/0400270302)明确包含 1.1.4 及更早版本，可以直接升到 1.1.5。佳能中国页面只写了 1.1.4，但列出的包名、固件文件名及字节数一致。实际操作遵循下载包内的简体中文 PDF。若机身已是 1.1.5，跳过这一阶段。

- [ ] 机身切到拍照模式，转盘调 M。按 MENU，在黄色扳手第 4 页查看机身固件版本，记录当前数值。升级时触控会停用，请用方向键和 SET。[佳能说明书第 321 页](https://gdlp01.c-wss.com/gds/5/0300010905/06/eos-rebelt5i-700d-im6-en.pdf#page=321)
- [ ] 备份照片并确认能读取。准备充满的可靠原厂电池、读卡器和一张空闲 SDHC 卡，建议 16 或 32 GB。取下手柄和外闪，拔掉 USB 线。格式化会清空卡上数据。
- [ ] 在相机里格式化备用卡。电脑上解压 `v115-t5i-700d-x7i-win.zip`，阅读中文说明。用读卡器把 `CCF14115.FIR` 放在卡的最外层，安全弹出。
- [ ] 按佳能 PDF 的存储卡升级流程，在机身「固件版本」中启动更新。确认目标版本为 **1.1.5** 后继续。写入期间不要断电、开卡仓、拔卡、取电池或操作按键。若有报错，记录原文，按佳能说明处理。
- [ ] 按完成提示重启。再次查看版本，拍一张并回放。**未验证 1.1.5 前，停在这一步。**

## ② 安装主线魔灯

1. **选包。** 在项目下载页找 EOS 700D，核对原厂版本 1.1.5。若有多个分支，优先项目通用开发分支（Development / dev）。`700D.115` 是机型和原厂版本组合。不要使用 GitHub 的源码 ZIP、200D 的 Release 或针对其他机型编译的模块。
2. **准备卡。** 再确认电池满电、备份完成。用机身格式化魔灯专用卡，首次可按项目建议选低级格式化。将下载包的全部内容解压到卡根目录。检查下图所列位置，文件名大小写可不同。不要多套一层以压缩包命名的文件夹。

   ```text
   SD 卡根目录
   ├── ML-SETUP.FIR
   ├── autoexec.bin
   └── ML/
       ├── modules/     想写脚本时检查有无 lua.mo
       └── scripts/     检查有无 hello.lua
   ```

3. **安装。** 安全弹出卡，关机插卡。拍照 M 档，MENU → 黄色扳手第 4 页 → 固件版本 → 更新。按屏幕提示完成。若屏幕显示 `Done!` 和 `Please restart your camera`，确认无报错后按提示重启。若另有 `To uninstall Magic Lantern` 倒计时，**安装时应在它结束前重启**。不同包的提示可能不同，以实际安装器为准。
4. **验证。** 在拍摄待机画面按垃圾桶键，确认能打开魔灯菜单。不要在照片回放画面试这个按键。进入实时取景，启用峰值对焦或斑马纹，必要时按 INFO 切换显示。试拍、回放、关机再开机。若安装器提示备份 `ML/LOGS/ROM*.BIN`，将这些文件私下保存到电脑。
5. **验证退路。** 等写卡灯熄灭，关机。打开卡仓盖后再等至少 5 秒，确认指示灯已灭才取卡。换一张普通非启动卡，确认能按佳能原厂流程拍摄。之后每次取卡也遵循这个顺序。

依据包括[项目安装文档](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/doc/INSTALL.txt)、[安装器的完成与卸载提示](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/src/installer.c#L364-L470)及[700D 专用配置](https://github.com/reticulatedpines/magiclantern_simplified/tree/dev/platform/700D.115)。安装文档有旧机型示例，700D 的版本以专用配置和相应发布包为准。

## 先体验哪些功能

| 目标 | 建议试用 | 如何判断效果 |
| --- | --- | --- |
| 手动对焦、检查曝光 | 实时取景里的峰值对焦、斑马纹、直方图 | 转动对焦环，看高亮边缘是否随焦平面移动。改变曝光，观察高光警示范围 |
| 风光、微距 | HDR 包围曝光、焦点包围拍摄 | 用三脚架拍一组，检查每张的曝光或焦点。自动移动焦点需要兼容的可电子驱动镜头，后期再合成 |
| 日落延时 | 先试普通间隔拍摄，再试 [adv_int](https://github.com/reticulatedpines/magiclantern_simplified/tree/dev/modules/adv_int) | 先拍短序列，再尝试逐渐调整间隔或曝光 |
| RAW 照片 | [ettr](https://github.com/reticulatedpines/magiclantern_simplified/tree/dev/modules/ettr) 自动向右曝光、[dual_iso](https://github.com/reticulatedpines/magiclantern_simplified/tree/dev/modules/dual_iso) 双 ISO | 分开测试。双 ISO 的 CR2 需用 cr2hdr 等工具处理，先保留普通 RAW 对照 |
| RAW 视频 | `mlv_lite`、`mlv_play`，按需研究 `crop_rec` | 从低分辨率短片起步，检查掉帧、写卡、回放及电脑解码。连续时长受卡速和模式限制 |
| 自定义功能 | `lua` | 先运行示例，再写自己的脚本 |

主线的 [700D 模块清单](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/platform/700D.115/modules.included)列有 19 个模块。根据[通用功能配置](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/src/all_features.h)和[700D 专属开关](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/platform/700D.115/features.h)，陷阱对焦和全屏 Magic Zoom 等已禁用。已下载的包可能与主线有差异。保留完整包，按需逐个启用模块，重启验证。初次测试建议关闭 SD 超频和自检模块。

## 继续开发

**第一步用 Lua 验证环境。** 在 Modules 里启用同包的 `lua.mo`，重启，进入 Scripts。如果有 [hello.lua](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/scripts/hello.lua)，手动运行，看到提示后按 SET 退出。只看见脚本文件并不能证明包里有 Lua 模块。不要从其他版本随意拷贝 `.mo`。

**第一个自定义功能可以是曝光信息卡。** 附带的 [EXPO.LUA](../scripts/examples/EXPO.LUA) 只读取快门、光圈和 ISO 并显示，按 SET 关闭，不触发快门。先确认上述示例能手动运行，再把 `EXPO.LUA` 复制到卡的 `ML/SCRIPTS/` 目录。若有同名文件，先换一个短英文文件名。重启后在 Scripts 里手动运行，保持 Autorun 关闭。调一档快门再运行，对照机身显示。

脚本依据[相机参数接口](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/modules/lua/lua_camera.c#L99-L147)和[脚本菜单实现](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/modules/lua/lua.c#L1018-L1043)编写。已用电脑上的 Lua 5.4 模拟两组快门参数和 SET 键，检查显示与退出流程，尚未在相机上运行。

```lua
-- Exposure check
-- Show current settings. Press SET to close.
local tv = tostring(camera.shutter)
local av = tostring(camera.aperture)
local iso = tostring(camera.iso)
menu.close()
console.show()
print("Shutter  " .. tv)
print("Aperture " .. av)
print("ISO      " .. iso)
print("SET to close")
key.wait(KEY.SET)
console.hide()
```

修改脚本通常只需更换卡上的脚本并重启，不需要反复运行安装器。后续可以写延时计划、曝光检查、按键菜单或拍摄日志。旧版 [Lua 文档](https://davidmilligan.github.io/ml-lua/)中有部分加载行为与新版本不同，优先对照同包示例及对应源码。

**需要实时处理时再写 C 模块。** [项目现行仓库](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/CONTRIBUTING.md)支持 Linux 和 Windows 的 WSL 开发。先按[编译指南](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/developer_guide/04_00_building_ML.md)配置 ARM 工具链、Make 和 Python 3，再从源码根目录进入 `platform/700D.115` 执行 `make -j4`。目标包在该目录的 `build/magiclantern.zip`。记录 Git 提交号，主程序与模块用同一版本编译。先保留一张已验证能用的卡，再用另一张试开发版。**不要把 `CONFIG_QEMU=y` 的模拟器构建放进真机。**

## 停用、卸载及异常处理

- **日常切回原厂拍摄**　关机，按前述等待规则换普通非启动卡。佳能固件仍是 1.1.5。
- **移除卡上的魔灯**　备份后在机内格式化，若有选项则选移除 Magic Lantern。**不要在启动卡上只删除 `autoexec.bin`**，否则可能导致黑屏卡死。
- **清除机身启动标志**　使用匹配的完整魔灯安装卡，再次运行其固件更新。按安装器明确的卸载提示操作。若屏幕明确写着等待倒计时卸载，等卸载成功并提示重启后再重启。此操作不回退佳能固件。
- **安装完成后正常开机或使用魔灯时卡死**　确认并非正在更新固件或写入安装设置。按[项目警告](https://github.com/reticulatedpines/magiclantern_simplified/blob/dev/doc/README.user)尽快取出电池，再取出魔灯卡，装回电池后无卡测试。若仍异常，停止反复试刷并联系维修。**佳能固件写入过程中切勿照此拔电池。**

## 本次核对范围

已核对佳能公告、魔灯机型配置、模块清单和安装器源码。魔灯主线在 2026 年 10 月仍有[针对 700D 等机型的 Dual ISO 修复](https://github.com/reticulatedpines/magiclantern_simplified/commit/9b065960e44c494b5b1edbc7381cbd78b6de9811)。官网构建列表受访问验证限制，未确认当前 700D 下载包的日期、校验值或是否包含这次修复。未连接或修改相机、存储卡，未做真机测试。
