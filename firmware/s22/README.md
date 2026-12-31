# Studio S22 · 700D.115 第一阶段

[实机检查与回退](../../docs/studio-s22.md) · [系统规划](../../docs/studio-next.md) · [配套发布文件](../../build/700D.115-s22/) · [复测记录](../../private/organization/s22-tests/real-validation.md)

## 从 S21 建立可复现的起点

从编译依赖提取 S21 真正链接进 700D 的 Studio 文件，合并改动过的上游文件。旧自制回放器和它的试验逻辑没有进入新主线。先用旧的构建信息从 [基线补丁](../../private/organization/s22-tests/baseline.patch) 和 S21 源文件重建。对照原包，符号表相同，18 个模块各差 4 字节，启动文件差 9 字节，差异限于构建元数据和启动校验。[基线比对](../../private/organization/s22-tests/baseline.log)。保留旧版构建入口及实拍备份。

[新构建](../../tools/build_s22.sh) 校验本地上游归档，创建独立 WSL 工作树，只对上游应用一份 [700D 集成补丁](700D.115.patch)，复制 [Studio 源码](src/)。复用已有字体、画面、语言包和 LUT 资源。S21 加速与校准仍参与构建，合并编码模块的 SHA-256 必须匹配。默认固定构建身份和时间。两次独立构建的 [82 项](release.sha256) 完全相同。

| ARM ELF | text | data | bss | 三段合计 |
| --- | ---: | ---: | ---: | ---: |
| S21 | 539348 | 57773 | 79872 | 676993 |
| S22 | 544858 | 57765 | 81152 | 683775 |
| 变化（字节） | +5510 | −8 | +1280 | +6782 |

这是链接段大小，实际运行的堆、任务栈和系统对象另计。未新增常驻绘制线程、显影线程或整屏画布。保留上游 tccrun 额外内存、模块构建规则覆盖及 Lua 标准 I/O 体积提示。

## 运行边界

| 入口 | 设计与约束 |
| --- | --- |
| [按键](src/studio_input.inc) · [事件](src/events.inc) | 弹窗、仪表和 LV 依序判断，保留原厂 SET 释放配对。拍摄监视、显影和配方确认各用独立唤醒通道。唤醒可合并，任务每次重查状态。信号缺失时有限时复查。64 条 × 16 字节的内存记录仅用于诊断。 |
| [运行时](src/runtime.inc) · [调度](src/work_policy.h) | 统一判定前台和显影阻塞原因。关机、半按、机身忙、取景、回放、对话框分别处理。写入最终文件前的限制严于后台计算。状态改变唤醒等待者，超时回查按情形采用 60、120 或 220 ms，均不代表实机响应保证。 |
| [内存](src/studio_memory.h) · [资源回收](src/reclaim.inc) | 记录 Studio 跟踪的在用大小、峰值、拍摄池借用及失败。可选显示缓冲不借拍摄池。分配后再查所有权，不符就释放。 |
| [仪表](display/README.md) · [菜单](src/menu_commit.inc) | 换页序号防止页面切走又回到同一地址时误提交。仪表复用私有画布并局部修复。700D 正向内屏菜单从一次核验过的页地址推导另一页，每 8 行复核状态与地址。切换瞬间仍可能有不足一次检查间隔的写入。 |
| [参数](params/README.md) | 快调请求带会话与目标，取消拍摄任务中 25 × 10 ms 的等待循环，通过属性通知及回读确认。菜单、取景共用装卷确认。AF 和画质沿用佳能。 |
| [文件流](src/stream.inc) · [CR2](src/cr2_preview.inc) | 加强回放、暂停、重开和复核之间的交接。在 CR2 复制和核验路径避免带着原始输入句柄进入回放等待。复用 S21 的原图保护、PND 和 JOK。FAT 两次改名之间的断电窗口依然存在。 |

## 复现

在本机 WSL 工程根目录执行。需要已配置的交叉工具、仿真依赖和本机私有测试素材。指定其他编译器、时间或源码会导致固定清单检查失败。重新开发时先生成新的版本目录，保留本版作为参照。

~~~bash
source ~/ml700d-work/env.sh
export SOURCE_DATE_EPOCH=1797842806 STUDIO_S15_RELEASE=s22
bash tools/build.sh s22
bash firmware/s22/verify.sh
# 追加整机、临时 FAT 镜像、连拍和重启测试
bash firmware/s22/verify.sh --camera
~~~

[验证脚本](verify.sh) 默认核对 82 项、运行时、参数、显示、模拟卡故障和 ARM 绘制。整机选项使用临时卡。故障与快门注入仅在临时树中，恢复测试重启使用配套正式包。开发中各组整机脚本分批运行。仿真按键和 SDIO 读取不能测得机身 LCD 延迟、真实吞吐或缓存刷新时刻。

- [主机复测](../../private/organization/s22-tests/verify-host.log) 覆盖合成镜头报告、失效页、信号缺失、时间回绕、内存及 I/O 失败、64 个记录槽。35 个回放删改情形都保留用户操作结果。三主题中英文 138 组 ARM 局部更新与强制重绘逐像素相同。
- [菜单](../../private/organization/s22-tests/rel-menu.log) 回读十款配方。[Av 页面往返](../../private/organization/s22-tests/rel-tr.log) 9,035 帧未发现异常变帧。[预选和取消](../../private/organization/s22-tests/rel-dial.log) 无属性误写。[六项参数往返](../../private/organization/s22-tests/rel-write.log) 均逐次确认。仿真不带真实镜头。
- [3133～3134](../../private/organization/s22-tests/rel-field-3133.log) 与 [3135～3136](../../private/organization/s22-tests/rel-field-3135.log) 以 S21 实机基础 JPG 和原始 CR2 为输入，模拟拍摄中再入队。十六个结果文件逐字节匹配四组历史进阶 JPG、CR2 及各自备份。每张都有 `E00 paired=1 raw=1`。四张测试与[中断及恢复](../../private/organization/s22-tests/real-validation.md)使用不同样本。

## 诊断字段

[只读工具](../../tools/s22_log.py) 接受单个文件或整个 ML/FILM 目录。加 `--json` 输出拆分字段，`--trace` 展开事件。耗时默认毫秒。写入按段限制在 8 × 256 KiB 内，无自动循环覆盖。写日志可能被拍摄或关机打断，缺行不能证明漏片。

| 字段 | 含义 |
| --- | --- |
| queue、total、wait | 排队、任务总时长、记录的暂停。active 为 total 减 wait，包含 I/O。publish 等与等待可能部分重合。 |
| crpart、chunk | CR2 准备、复制、核验、提交耗时，后三段扣除记录的显式等待。块大小以字节计。 |
| tus、maxus | JPEG 流读写累计微秒，以及 JPEG 流与 CR2 主体各自最长的单次已计时 I/O 微秒。未覆盖整个文件系统。 |
| stalls | 快门、机身忙、取景、回放、对话框五类等待。不含所有上下文保存和恢复时间。 |
| ram、lcd | 当前、峰值、当前借用拍摄内存、借用峰值、块数、拒绝次数。显示状态变化序号、翻页、放弃提交、修补及复用次数。累计量以本次启动为准。 |
| skipped、unsaved、lost、trim | 任务持久化未成功计数、未写成功的日志、环形记录被覆盖数和本次因篇幅略去的旧记录。不能直接作为漏拍张数。 |
| seq、trace | 事件结束序号与最近至多 16 条十六进制记录，包含时钟、类型、两个参数。[枚举](src/studio_runtime.h) |

当前阶段保留原生 PLAY、原有成像算法和照片记录格式。完整的逐张队列界面、跨版本任务身份升级、硬件编解码与显影提速实验见[后续规划](../../docs/studio-next.md)。
