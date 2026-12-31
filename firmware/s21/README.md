# Studio S21 · 700D.115

[用户指南](../../docs/film-s21.md) · [主机测试](TESTS.md) · [仿真结果](../../private/organization/s21-tests/real-validation.md) · [启动断言分析](../../private/organization/s21-inspect/ctg.md) · [加速测量](accel/README.md) · [校准对照](experiment/README.md)

## 变更

1. S20 将 CR2 的主预览指向文件末尾。佳能目录任务会按预览起点分配内存，导致 29 张照片的请求量达到 22,081,952～29,558,160 字节。S21 在新文件中保留原件的主预览起点，替换旧预览并按四字节边界移动后续两个数据块。限本机验证过的 700D.115 全尺寸布局。对新文件分段重读，原件移入 BACKUP 后才换入。32 张修复结果的目录内存申请与各自原件逐次相同。
2. [显影任务接入](../../tools/s21_work.py)在进入佳能回放时暂停，工作线程在检查点关闭照片输入。回来时核对原文件再定位。暂停发生于安全检查点，不能中止已经交给卡的同步调用。[写入与复核](stream.inc)按扇区调整长写入，用对齐的 32 位字批量比较，仍核对每字节和尾部。
3. [关机事件](shutdown/apply.py)先发停止信号，不从佳能通知回调执行卡操作或强制释放任意任务的句柄。显影中延长自动休眠计时。初次访问胶片页才读取胶卷图片。
4. [恢复记录](pending.inc)仅由新拍监视器发起。每个 80 字节的 PND 保留配方编号、路径、原始长度与文件头校验。配对时还记录 CR2 的前 4096 字节摘要。JOK 记录临时 JPEG 全文件校验与长度。重启后在待机分批检查，JPEG 已换入时走单独 CR2 路径并核验进阶 JPEG 全文。没有可验证的文件对就跳过。胶片页取消会使旧任务失效，在空闲时清理相应记录。记录创建失败仍可进行当次显影，重启恢复依赖已落卡的记录。
5. [JPEG 加速](accel/README.md)调整解码、定点变换、发码和逐行空间卷积。保留全尺寸、采样和量化方式。十款默认胶片用离线校准参数，保留自定义配方兼容路径，未提高逐像素插值次数。对照 C200 四张外拍的完整处理，JPEG 重编码前相对暗房的平均通道绝对误差由 0.29329 降到 0.26359 级。

## 测量范围

外拍 3103～3132 除 3125 共 29 组。S20 留下 26 条成功记录，入队到开始平均 228.2 秒，最长 605.6 秒。开始后到结束平均 109.6 秒，含等待。解码平均 17.9 秒、调色 27.0 秒、编码 20.1 秒、CR2 阶段 31.0 秒。日志字段存在重叠，不能相加。另三组在电脑补显影。详见[逐张清单](../../private/organization/s21-inspect/repair.json)。

三张 5184 × 3456 实拍的 ARM 仿真累计 JPEG 与调色指令估算减少 9.48%。未测量 S21 真机卡速度、整张耗时和连拍吞吐。连续拍摄仍可能积压。保留双文件与完整回读，不通过降低画质或跳过核验换取速度。若关闭 CR2 胶片预览可省下整段复制和复核，但会影响佳能配对回放。

## 构建与复测

在项目根目录下的本机 WSL Ubuntu 中执行。需要本机工具链、上游压缩包、700D 转储及测试照片。已有发布目录会被构建覆盖，请先保存需留用的版本。

~~~bash
source ~/ml700d-work/env.sh
bash tools/build.sh s21
export STUDIO_S15_RELEASE=s21
python3 -B emulation/run.py --build s21 --test
python3 -B emulation/s6_av.py --build s21 --saved
python3 -B emulation/s16_runtime_monitor.py
python3 -B emulation/s16_live_test.py --tree s21 --mode regular
python3 -B emulation/s18_queue.py
python3 -B emulation/s18_queue.py --borrow-dma
python3 -B emulation/s15_auto.py --fault publish
python3 -B emulation/s21_delete.py
~~~

以上项目通过。Av 复测抽查 589 帧。最后一项使用一次性虚拟卡与插桩模拟回放状态，分别删除、同名更换、保持原图，检查输入关闭、进度暂停和退出后的照片。恢复、关机和实拍复测见[单独记录](../../private/organization/s21-tests/real-validation.md)。仿真验证主预览读取，不代表机身液晶显示和所有缓存路径。FAT 改名仍存在短暂断电窗口，参见[异常恢复](../../docs/film-s21.md#异常恢复)。

## 本次构建 SHA-256

- autoexec.bin　`8bd5d6cd086e3e53b6d59e48c22516e0959fab49dff3ae0d1fc2de02380396c9`
- ML/FILM/JSTREAM.MO　`110182d725b0a9dfd9db0faf5d4b6d9c964a32f718141d78d27e7533095c8567`

[发布目录](../../build/700D.115-s21/)与对应模块、符号表配套使用。此次没有刷写相机 ROM。

This software is based in part on the work of the Independent JPEG Group.
