# Studio S35 · 700D.115

[用户说明](../../docs/studio-s35.md) · [独立验证](../../private/organization/s35-tests/README.md) · [离线研究](../../research/s35/README.md) · [固定清单](release.sha256)

## 构建与回归

在本机项目根目录使用 Ubuntu 和现有工具链。保留 S34 作为升级基线。正式构建写入 build/700D.115-s35。独立重建需给出新的输出目录。不要覆盖原有记录。

```sh
source ~/ml700d-work/env.sh
bash tools/build.sh s35
cmp build/700D.115-s35.sha256 firmware/s35/release.sha256
python3 -B firmware/s35/host/test.py
python3 -B firmware/s35/host/ram.py
python3 -B firmware/s35/host/grid_arm.py
python3 -B firmware/s33/heap/test_arm.py --tree "$(cat ~/ml700d-work/s35.path)"
python3 -B research/s35/cache/check.py --linked --virtual
python3 -B firmware/s35/tests/suite.py --jobs 4 --extra
python3 -B emulation/run.py --build s35 --test
```

Windows 使用 `python -B -X utf8 -m unittest discover -s studio-link` 和 [离线验收](tests/verify.py)。[更新脚本](transition.py) 默认只做 plan。stage 前提为 S34 版本、卡内清单和电量通过核对，接着先备份、暂存并回读。安装必须在机身确认。verify 核查但保留暂存，finish 仅在 37 项文件正确、包全文一致且供电足够时清除本次暂存。

## 变化与约束

1. [构建补丁](apply.py) 继承 S34 的队列、发布、关机保护和 JSTREAM.MO。在本机软件解码之后、胶片调色之前取参考点。不改图像字节。未把研究目录里的控制器装入相机。
2. [存储](probe/storage.h) 在已有表区保留 6 KiB，较 S34 多 2 KiB。启动保留区增加 2,304 字节。新增 [FileCache 只读统计](cache/cache_counts.inc) 只在任务上下文做边界和两遍校验。
3. [硬件观测](probe/watch.inc) 继续使用 Test+ 指令 11。R28/W22、R28/W21、R13/W20、R25/W18 分别有 12、16、6、22 条聚合槽。W21 的单端与双端拆成 12 和 4 条独立空间。时钟、任务序号、机身授权、有效期和回调时限继续生效。只观察佳能已启动的工作，不编程 DMA、启动中断或变更缓冲所有权。
4. [固定点](probe/heap.inc) 横向 8 列，纵向 16 行。坐标为 x=320+640i、y=104+216j。两半幅各 64 个四字节组。缩小图需先确认 W18 写入形状，再观察 R25 以相同物理基址读出 1944 × 1296。只接受完整落在已配置的 256 MiB RAM 范围、避开低 16 MiB、按字对齐的缓冲。每个字双读，读取后再检查活动状态、路由和基址。原始地址只在本机易失区使用，不通过 USB 返回。
5. [电脑解析](../../studio-link/sample35.py) 校验 1,920 字节记录、编号、缺测行、标志和保留区。没有匹配的完整窗口时只报告缓存。cache 数组按 CacheList、CreateList 排列，先参考 native 的阶段掩码。单次采样失败不会重发快门。
