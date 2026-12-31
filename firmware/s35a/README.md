# Studio S35.1 · EOS 700D 1.1.5

[构建基线](../s35/README.md) · [实机结果](../../private/organization/s35a-tests/README.md) · [原厂两次编码](../../research/s35/field/passes.py) · [使用说明](../../docs/studio-s35.md)

## 改动

[增量补丁](apply.py) 在 S35 之后执行。[窗口规则](window.inc) 代替原先按时间间隔划分上下半幅的逻辑。原厂 700D.115 指令重放表明，前半图编码完成和 YUV 就绪都到达后，原厂会再次为 R28 装入后半图。若只看两次全尺寸 JPEG 任务开头，两次都取到上半图。

1. 仅在 Test+ 显式请求的原厂拍摄窗口内采样。要求 R28/W22 控制字、几何、路由、任务序号及机身状态同时相符。
2. 上半幅 8 行全部取得，才接受原厂实际重新设置的源地址。地址相对上一段必须增加 17,915,904 字节。只用差值判断，读取时重新取得机身提供的地址，检查整个区间和对齐，并在采样后复查。电脑无法指定地址或点位。
3. 遇到缩略图、间隔超过 12 tick、距上半幅起点超过 110 tick 或地址一致性检查失败，停止为两半幅补点。缩小图继续独立核对 W18 写入后相同缓冲被 R25 读到的条件。采样不全要保留缺测状态。
4. 未采到任一原厂像素时跳过 RGB 参考采集，不发送空窗口的参考数据。电脑端也会拒收旧版可能产生的无原厂点参考数据。普通试拍的报告只含阶段计数和任务信息，图像区全零。采样协议仍为 1,920 字节。
5. 没有给相机增加主动编解码指令。日常 JPEG、LUT 数据、RAW 和胶片算法与 S35 相同。启动保留区增加 256 字节，工作表大小不变。

## 离线复验

在 WSL 项目根目录使用本机工具链。版本清单固定，重建后先比较。测试产物单独写到 private/organization/s35a-tests。

```sh
source ~/ml700d-work/env.sh
bash tools/build.sh s35a
cmp build/700D.115-s35a.sha256 firmware/s35a/release.sha256
python3 -B firmware/s35a/host/test.py
python3 -B firmware/s35a/host/ram.py
python3 -B firmware/s35a/host/irq_stack.py
python3 -B firmware/s33/heap/test_arm.py --tree "$(cat ~/ml700d-work/s35a.path)"
python3 -Bu firmware/s35a/tests/suite.py --jobs 5 --extra
python3 -B emulation/run.py --build s35a --test
```

Windows 下运行 `python -B -X utf8 firmware/s35a/tests/verify.py` 核对构建和验收记录。[升级工具](transition.py) 默认离线，stage 仅从匹配的 S35 暂存，finish 在重新核对 37 项并逐字节确认暂存包后清理。须在机身完成两次 SET 确认，重启生效。
