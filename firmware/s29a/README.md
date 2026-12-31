# Studio S29.1 · EOS 700D 1.1.5

[使用说明与回退](../../docs/studio-s29a.md) · [87 项发布清单](release.sha256) · [本机证据](../../private/organization/s29a-tests/README.md) · [研究边界](../../research/s29a/README.md)

## 源码分工

| 路径 | 责任 |
|---|---|
| [overlay/lab](overlay/lab/) | 基于 S28 的整文件替换，仅替换 lab.inc 与 pause.inc，处理播放让出与重新验证。 |
| [pause](pause/README.md) | 复现 3172 实拍、源变更保护、重启、重复回放和 CR2 阶段。 |
| [core](core/) | 以 [apply.py](core/apply.py) 在临时构建树接入两个 include。内存分配和释放记账，运行时检查菜单、关机、拍摄、显影和回放状态。 |
| [jpwatch](jpwatch/) | 可选模块，显式启动才申请记录缓冲。需使用同版 700D_115.sym。 |
| [trace](trace/README.md) | JP29 v3 文档及测试。[解析工具](../../tools/s29a_trace.py)兼容 v2。 |
| [verify.py](verify.py) | 电脑端只读交付检查。使用本轮留存的仿真记录和第二次构建。 |

[构建入口](../../tools/build_s29a.sh) 从已校验的上游归档新建临时源码树，按 S28 → 资源策略 → 本次增量顺序合成。依赖[原 S28 工具链和产物](../s28/README.md)、S29 中文标签与本项目本地资源。构建时重新编译 JSTREAM 并核对 S28 文件。S28 及 S29 历史包原位保留。

## 复核

在 WSL 项目根目录执行。默认构建会覆盖同版本输出，另传目标目录可单独编译。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s29a
(cd build/700D.115-s29a && sha256sum -c --quiet ../../firmware/s29a/release.sha256)
python3 -Bu emulation/run.py --build s29a --test
python3 -Bu firmware/s29a/trace/check.py
python3 -Bu firmware/s29a/pause/guard.py
python3 -Bu firmware/s29a/verify.py
~~~

`core/check.c` 可在主机用 GCC 加 `-Wall -Werror -fsanitize=address,undefined -no-pie` 编译运行。另见[队列重放](pause/README.md)、[原厂对照](../../research/s29a/compat/README.md)和[整机记录复测](../../private/organization/s29a-tests/sessions.json)。

## 接口约束

`studio_jp_snapshot(out,12)` 仅供普通任务使用。内存信号量有界等待，失败时整组样本无效。先在 ML 锁下读实际用量和累计次数，解锁后获取三个系统堆指标。各时刻的系统堆读数不具备原子性。成功返回 1，最后一字 bit0 是当前记录写入许可。只有实际显示魔灯菜单且通过空闲检查才允许，覆盖佳能菜单宿主和仪表上的直接快捷页。普通待机、原生菜单、原生回放均无许可。

调用侧还需观察到从待机按下垃圾桶，等待按键稳定并在 I/O 前重新检查。当前接口只能统计 ML 分配与释放，无法直接观察佳能内部内存集合的生命周期。未改动原厂 ROM、JPEG 编码器或 EDMAC 通道。
