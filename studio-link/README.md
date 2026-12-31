# Studio Link · EOS 700D · S39

在源码副本中可直接执行 `python -B -m unittest discover -s studio-link`。找不到原机 S29.1 记录时，调试中心显示五条[合成演示数据](fixtures/S28.LOG)，编号沿用回归测试的固定值。它们仅用于演示和测试，不能作为实拍计时。真实联机操作仍需正确的配套版本和机身授权。

[S39 实机图带](../firmware/s39/README.md) · [显影结果](../docs/studio-s39.md)。默认控制台不触发图带实验。长期 Upload+ 和 Test+ 开启时只连接可信电脑。

[S38.1 一次性图像试验](../firmware/s38a/README.md) · [实测报告](../private/organization/s38a-tests/field.html)。USB 试拍开启时只连接可信电脑，常规控制台不会自动发起色块试验。

[S37 联机试拍](../docs/studio-s37.md) · [实测](../private/organization/s37-tests/field.html) · [源码](../firmware/s37/README.md) · [研究](../research/s37/README.md)

S37 的 Test+ 专项试拍支持 300 秒内按同号任务读取基础 JPEG、CR2 原始备份。只有明确使用 `--source-pair` 时基准工具才将这两份备份另存到本机。像素块及文件请留在本地。只连接可信电脑。

[S37.1 升级](../firmware/s37a/transition.py) · [S37 升级](../firmware/s37/transition.py) · [新协议](sample37.py) · [S36 说明](../docs/studio-s36.md) · [S36 升级](../firmware/s36/transition.py) · [S36.1 升级](../firmware/s36a/transition.py) · [时序解析](sample36.py)

机身状态的 why 是当前最先匹配的忙碌原因，bench.py 默认只查询状态。S36 与 S36.1 仍需先在机身开启 Test+，再明确发出单拍请求。专项回读增加 1,056 或 1,120 字节。旧版不请求额外数据。

[S35.1 更新脚本](../firmware/s35a/transition.py) 默认只核对本机构建。旧版 S35 和新版 S35.1 各有独立的发布清单。更新前在机身和备份中逐项核对 37 个文件，差异仅限启动程序、符号表与说明文件。上传后仍需在机身核码、重启，安装后只清理与本次更新逐字节相同的暂存包。两版使用相同的报告长度和试拍授权，分组时请保留 before.json 内的准确版本号。

[S35 操作](../docs/studio-s35.md) · [像素协议](sample35.py) · [离线质量对照](../research/s35/pixels/README.md)

[S35.1](../firmware/s35a/README.md) 沿用 1,920 字节格式，在同一轮编码内判断 R28 换址。机身和电脑都会排除空采样窗口遗留的参考点。

S35 在成功的 Test+ 试拍后收取 1,920 字节的附加报告。普通联机试拍返回文件缓存计数，图像区全零。显式 --probe-digic 的采样报告还含本次照片的稀疏颜色信息。授权接线的电脑能读到这些信息。报告仅保存在本地，分享前请检查内容。上传和试拍仍分别核对机身授权。遇到报告不完整先查机身文件号和任务，禁止把重新拍摄当作重读。

[S34 使用说明](../docs/studio-s34.md) · [验证](../private/organization/s34-tests/README.md) · [采集解析](sample34.py)

在 Test+ 下运行 `python -B studio-link/sample34.py` 只读取 592 字节的分类统计。运行 `bench.py` 无参数只读状态。显式单拍才调用佳能接口，每张另存 native.json，保留 heap.json。只有主动请求 --probe-digic 时才返回 3,200 字节通道汇总。启动 [待机对照](../research/s34/field/idle.py) 会占用一次授权序号并刷新试拍观测窗口，不触发快门。观测窗口间隔至少 12 秒。先保存需要的报告再做下一次。accounting 中的 counts 依次为 Suite、Chunk、其他块新增数。compatible_with_cache 表示净变化符合三项文件缓存模型，不能识别单块所有权。缺测或文件号不连续时不计算。

[S33 实拍说明](../docs/studio-s33.md) · [S33 验证](../private/organization/s33-tests/README.md) · [R28 与 W22](../research/s33/README.md)

S33 的 Test+ 采样工具在每次成功试拍后读取小堆报告 heap.json。默认不开通道观测，加 --probe-digic 才同时保存 digic.json。仅读取上次的固定长度汇总，不接受任意地址。电脑端需要与机身版本配套，旧版读取长度不适用。相机或读卡器发生故障时不要重发试拍，先查照片号与任务。

[S32 实拍与硬件观测](../docs/studio-s32.md) · [S32 实测](../private/organization/s32-tests/README.md) · [报告读取](digic.py)

S32 延用 Test+。普通请求不启动硬件观测。显式选择一次 --probe-digic 时，机身在提交给佳能单拍接口前开启一个被动采样窗口。测量耗时请与普通请求分组。

[S31 联机实拍与撤销步骤](../docs/studio-s31.md) · [本机实测](../private/organization/s31-tests/README.md) · [采样工具](bench.py)

长期开发时，机身第 4 行已有 Upload+，再到第 8 行「USB 试拍」按一次 SET 打开 **Test+**。退出菜单，打开自动保存并等待写卡结束。正常重启会保留许可，连接时不会自动拍照。仅连接可信电脑，第 8 行再按一次 SET 可撤销。执行 `python -B -X utf8 studio-link/bench.py` 默认只查状态。

| 我想做什么 | Windows 入口 | 最低机身授权 |
|---|---|---|
| 查看显影详情、下载日志、备份程序、比较版本 | [Start.cmd · 调试中心](Start.cmd) | 读机身时选 Read，查看本地记录无需连接 |
| 暂存程序、胶卷或恢复包 | [Start.cmd · 调试中心](Start.cmd) | Upload，安装另需机身核码 |
| 预览仪表、浏览菜单、保存截图 | [Remote.cmd · 画面控制台](Remote.cmd) | Upload 和「USB 调试 → Panel」 |
| 查看最近一张 JPEG | [Remote.cmd · 最近 JPEG](Remote.cmd) | S30.2 及以上、Upload 和 Panel 或更高，拍摄与显影均已结束 |
| 请求实际拍摄一张照片 | [Remote.cmd · 画面控制台](Remote.cmd) | Upload 和「USB 调试 → Shot x1」，或 S31 的 Upload+ 和 Test+，电脑再次确认 |

**验证进度**　S30.2 [整机仿真](../private/organization/s30b-tests/transport/loop-5f00f805/stages.json)已读完 5 张离屏画面，共 110 个像素分块。可查看[仪表](../private/organization/s30b-tests/transport/loop-5f00f805/dash.png)、[快捷](../private/organization/s30b-tests/transport/loop-5f00f805/quick.png)和[胶卷页](../private/organization/s30b-tests/transport/loop-5f00f805/right.png)。[实机记录](../private/organization/s30b-tests/README.md)已确认接线锁键期间可连续切换离屏画面。佳能接口实拍 3199 一张，显影后通过 USB 核对成片并切回仪表。机身实体屏幕与佳能 PLAY 在本次接线状态不可用。

## 连接与授权

1. EOS 700D 1.1.5 开机，切到拍照模式。在垃圾桶菜单的「调试」第 4 行选择「USB 联机」。只读用 Read，暂存更新或画面调试用 Upload。普通授权有效期为 10 分钟。
2. 看画面时，在第 7 行「USB 调试」选 Panel。仅在准备实拍时选 Shot x1。退出菜单，连接 Mini-USB 数据线。若已经接线且授权仍有效，可直接打开对应程序。
3. 使用 Windows 的 Python 3、Tk 和系统驱动。双击入口后，点击「连接相机」。首选 WPD。识别失败时先断开软件会话，再试 WIA。切换工具时，先在原窗口断开连接，等传输结束后再打开另一个窗口。请勿同时运行 EOS Utility、桌面轮询和命令行。

S30 起，第 6 行「USB 长期」可保存 Read 或 Upload，第 4 行会显示加号。**长期授权对任何接入的 USB 主机有效，断开电脑和关机都不会撤销。** 结束长期联调后，在有加号的第 4 行按一次 SET，保存配置并重启复查。S30.1 和 S30.2 的「USB 调试」只在本次开机有效，重启后即使显示 Upload+，也需重新选择 Panel。

## 画面控制台

建议先点「拍摄仪表」，再点「快捷菜单」，用电脑键盘或窗口内的方向键浏览。画面上方显示来源。点击「保存 PNG」保存当前显示的 720 × 480 截图，已存在的文件不会被覆盖。

| 界面提示 | 如何操作 |
|---|---|
| 离屏帧 | 相机用当前参数、主题和语言重新绘制。机内约保留 8 秒，过期后再点「拍摄仪表」或「快捷菜单」。电脑上的截图仍可保存。 |
| 机身前屏 | 「读取机身前屏」只取 LCD 图形层，不含取景或回放的照片底图。前屏逐块读取，切换页面时可能出现前后帧混合。 |
| 近似配色 | 机身调色板暂不可读，电脑改用近似颜色。即使标为「机身基色」，局部强调色也可能略有差别。 |
| 机身菜单 | 方向键会操作已打开的魔灯顶层菜单。控制台没有远程 SET、删除、授权或安装按钮。 |
| 屏幕暗或按键锁定 | 使用离屏预览和最近 JPEG。前屏需亮屏，实际菜单、PLAY 和魔灯按键单拍都受机身锁限制。 |

早期接线试验中，机身 PLAY 键未进入回放，半按也未观察到忙信号。真实按键请求显示「指令已发送」时，请用「刷新」核对菜单、回放状态或照片编号。单拍要求单张驱动、P/Tv/Av/M、非 B 门、关闭反光镜预升、电量及剩余张数充足。走魔灯快门路径时，一次请求即消耗 Shot x1。**超时或未观察到编号变化时，先核实机身和文件，不要重复触发快门。**

### USB 回看与佳能单拍

- 同一根线可以完成机内绘图、读取已显影 JPEG 和返回仪表。按「刷新」，等显影结束、队列清空，再点「最近 JPEG」。取相机当前编号对应的 100CANON/IMG_xxxx.JPG。照片已删除、目录不同或只有 RAW 时会提示失败。按钮不会向机身发送 PLAY。
- 照片在电脑内存中解码。滚轮以指针为中心缩放，拖动平移，双击切换全图和 100%。「保存 PNG」只保存当前视图。切回仪表后释放查看用的全图。回看使用 Pillow 和本机已安装的 32 位佳能 EDSDK，切换接口时暂时释放 WPD，保持数据线连接即可。
- 实机观测到 screen=0、locked=95 时，单拍可走佳能接口。选择 Shot x1，确认 P/Tv/Av/M、单张驱动、闪光灯收起、反光镜预升关闭、机位和朝向安全、电量与空间充足，点击「佳能单拍」并在电脑确认。助手不会修改拍摄参数或自动重试。确认后若机身忙、模式或存储目标不符合要求，停止操作。命令行 shot 仅请求魔灯键，不会自动切换路径。
- S31 的「佳能单拍」先由机身核对新序号和拍摄条件，交接后 Shot x1 回到 Panel，Test+ 保留。每次交接至少间隔 12 秒，未成功也不会自动重发。授权仅约束 Studio Link，其他程序仍可独立使用佳能接口。S30.2 的旧版控制台在电脑上按本次开机时间限制试拍，机身上的 Shot x1 不会随佳能接口拍摄而清掉。

## 调试中心

启动时先显示最近一次完整且通过校验的本地下载记录，找不到时显示 S29.1 的五张样本。连接相机后点击「下载日志」，选中照片并打开「显影详情」。S30 及以上可查看 JPEG 内存分配、回放重做和 CR2 批次记录。

![最近一次已验证的下载记录](../private/organization/link-tests/ui/latest-offline.png)

## 目录与入口

| 文件 | 内容 |
|---|---|
| [desktop.py](desktop.py) | 图形界面，后台单次任务，限时授权、状态轮询、操作反馈 |
| [remote.py](remote.py) · [离线测试](test_remote.py) | 画面控制台、命令行截图、菜单导航和单次按键请求 |
| [review.py](review.py) · [佳能接口](canon-info.ps1) | USB 成片回看与佳能单拍。[读图测试](test_review.py)和[单拍测试](test_capture.py)均使用模拟接口 |
| [link_client.py](link_client.py) | 会话、文件备份、构建核对、差异包、日志解析 |
| [probe.py](probe.py) | 首次只读验收。核对机身状态、实拍日志和跨分块的符号表 |
| [local_logs.py](local_logs.py) | 离线核对下载记录、日志分段与 SHA-256，跳过残缺下载 |
| [trial.py](trial.py) · [note_trial.py](note_trial.py) | S29.2 专用验收工具。无参数仅在电脑计算，不连接机身。测试范围取决于机身授权与明确选项 |
| [transport](transport/README.md) | WPD 与 WIA 备选，隔离进程与超时 |
| [本地留档](../private/studio-link/README.md) | 本机日志、37 个受管文件的备份、首轮只读结果 |

[首次连接](../docs/studio-s29b.md) · [长期联机与调试](../docs/studio-s30.md) · [机身协议](../firmware/link/README.md) · [早期实机记录](../private/organization/link-tests/README.md) · [S30.1 验收](../private/organization/s30a-tests/README.md)

## 命令行

在工程根目录运行。两种接口一次只选一个。日志、备份和比较都会在电脑上产生新目录。命令行 offline 保留固定五张对照数据。状态输出的 authorized 表示已获授权，不打印会话值。超时后不要盲目重发写命令。

~~~powershell
python -B -X utf8 studio-link/link_client.py offline
python -B -X utf8 studio-link/link_client.py status --backend wia
python -B -X utf8 studio-link/link_client.py logs
python -B -X utf8 studio-link/link_client.py backup
python -B -X utf8 studio-link/link_client.py compare
~~~

以下画面命令适用于 S30.1 和 S30.2。第二行在一次连接中依次绘制仪表、快捷、右移、下移和左移，并逐张保存 PNG。省略 `--out` 时，截图存入 `private/studio-link/screens` 下的新目录。截图可能含有拍摄参数。单次 `menu`、`play` 以及需要明确确认的 `shot --confirm-shot` 须分别运行。

~~~powershell
python -B -X utf8 studio-link/remote.py status
python -B -X utf8 studio-link/remote.py dash quick right down left --out private/studio-link/screens/demo
python -B -X utf8 studio-link/remote.py front
~~~

只检查桌面程序时，使用 `python -B -X utf8 studio-link/test_remote.py -v`。它使用模拟设备，不枚举 USB、不连接相机。

## 开发包的生命周期

[首次实机演练](../private/organization/link-tests/README.md)通过了单个说明文件的安装、恢复和重启后比对。测试时只将编号 1018 放入差异包。普通「更新程序」包含所选构建的全部受管差异，上传前请先做「比较差异」。新版本的启动文件、模块及胶卷仍需单独验收。

1. 默认发布包匹配相机当前版本。要升级到 S30.2，在「程序维护 → 选择…」手动指定 `build/700D.115-s30b`，再点「比较差异」。选中的目录应直接包含 autoexec.bin 和 ML。电脑的备份仅涵盖 37 个受管文件，不含照片或个人配置。
2. 需要自行构建时，在 WSL 运行 `bash tools/build.sh s30b "$PWD/build/dev-link"`，输出目录旁会生成 `dev-link.sha256`。更新配方可设置 `STUDIO_BANK` 为含完整 01.BIN 至 10.BIN 的绝对路径，构建器逐个核验并同步编译队列配方表。适用于本工程 33 阶 S11F 二进制，不直接接受 .cube。
3. 点击「更新程序」前，确认机身选 Upload、电量正常、队列空闲。限时授权需至少剩余 45 秒。程序先备份，再生成并上传不超过 4 MiB 的差异包。旧暂存包会被覆盖，既往电脑备份保留。程序更新包含配套核心和符号表，胶卷更新还会核验关联项目。恢复时选择带 manifest.json 的完整联机备份目录。
4. 传输完成后电脑会整包回读。出现 12 位校验码才进入确认流程。断开电脑会话，拔线，机身「调试 → USB 更新」按 SET。对照两端显示的 12 位码，完全一致且确认包来自自己时才在 30 秒内再按 SET。否则不要继续。显示 Restart 后正常关机再开机，重新连接后比较版本。机身上电不自动安装。
5. Invalid 或 Not ready 表示校验或条件不符。Reverted 表示本次切换失败并已退回。出现 Use reader! 时先检查卡上的 ML/LINK/Uxxxxxxx 和电脑备份，再用读卡器恢复。**多文件改名不能保证断电后仍可启动。** 传输授权、短码和 SHA-256 不能证明发布者身份，只连接可信电脑。

### 上传后、安装前意外重启

**先看相机当前运行版本。** 只有已经运行 S30.2 的机身，才支持重启后重新检查完整暂存包。正在从 S30.1 升级到 S30.2 时，仍由旧版处理，重启后需先核对版本、备份和暂存内容，再按旧版流程重新上传。

在 S30.2 上，重启会清空内存中的接收计数。因此 `received=0` 不能证明暂存文件已经消失。进入机身「调试 → USB 更新」，看到 `SET: Check` 后按一次 SET。相机会检查暂存包、机型和当前目标文件。只有新显示的 12 位码与电脑为**本次完整上传**给出的码完全相同，才在 30 秒内再次按 SET。没有可核对的码、显示 No package 或 Invalid 时不要继续。重启本身不会安装程序。

上传失败时，用 `remote.py status` 查看 S30.2 状态中的 `io`，同时保留电脑报错。该字段只记录部分暂存故障，0 不代表上传或安装成功。

| io | 检查方向 |
|---|---|
| 1、2 | 卡不可用，或相机仍忙 |
| 3、4、5 | 本次安装流程已结束或需恢复、显影待核对、电量不足 |
| 6、7、8 | 暂存目录不可用、旧包大小或清理条件异常、旧包未能清除 |

[重启恢复与回滚测试](../firmware/s30/recover/tests/README.md)

## 佳能试拍诊断

[单拍入口](review.py)为每次明确授权的快门请求创建独立的四字节临时状态。[本机佳能接口](canon-info.ps1)只写阶段和调用结果，不写入照片、设备号、路径或授权内容。超过 35 秒或接口报错时，电脑会显示最后可见的阶段。打开会话、读取属性、发起快门、接口返回、结束会话可以分别判断。拿到接口成功返回仍需核对实际文件号、日志和照片。没有记录时不猜测结果。

出现超时应先确认卡灯、镜头盖、光线和对焦，读取机身状态，不自动重复拍摄。若机身一直忙，等待写卡结束后正常关机重启。以实际文件号为准，再决定是否开始新的独立试拍。[离线测试](test_sdk_phase.py)
