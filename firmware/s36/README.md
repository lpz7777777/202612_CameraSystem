# 700D.115 · S36

[上一版](../s35a/README.md) · [调色](accel/README.md) · [S36.1 诊断修订](../s36a/README.md) · [回归记录](../../private/organization/s36-tests/README.md)

构建入口为 `bash tools/build.sh s36`。脚本在新的工作树应用 S35.1 后执行 [apply.py](apply.py)，再由 [accel/apply.py](accel/apply.py) 兼容旧票据。机身校验新模块的长度和散列。发布仍需同时替换启动文件、符号表、JSTREAM.MO 和说明，十份胶片数据不变。[升级校验](transition.py)默认只生成本地计划。

## 两条独立事件

- [写端](segments.inc)要求已有一行成功的 R28 读数。只接受首段 0x20000001 后的 0x20000003，输出配置、范围和新基址均须有效。只读配置镜像，绝不读取 W22 码流。W22 写端换段不会触发下半幅读取。采点后复查 W22 控制字、几何和地址，变化时丢弃刚才的读数。
- 读端沿用 [S35.1](../s35a/window.inc) 的实际源地址变化、上半幅读满、行内双读与路由复核。间断超过 12 tick、总跨度超过 110 tick、出现缩略图或源不连续时退出该轮。缺测保留空值。
- [时间线](trace.inc)仅随 Test+ 的专项请求工作。每次最多 5,000 个采样周期。原有单次 350 µs 和 64 次后平均 60 µs 的退出条件不变。128 项变化记录写满后只计丢失，不会分配。时钟关闭和异常状态单列。不会修改原厂回调或 DMA 配置。
- 额外静态表 1,024 字节，启动保留区比 S35.1 增加 1,280 字节。USB 状态新增 why，沿用原判断顺序，只报告首个忙因。二进制采样与序号、授权、固定长度绑定，电脑端 [sample36.py](../../studio-link/sample36.py) 负责验证。仅识别冷态编码注册的限制在 S36.1 修正。

## 复验

WSL 载入现有开发环境后，在根目录执行以下命令。整机测试会使用私有虚拟卡。复核脚本还读取已保存的独立重建、内存和电脑端测试记录。

~~~sh
source ~/ml700d-work/env.sh
bash tools/build.sh s36
cmp build/700D.115-s36.sha256 firmware/s36/release.sha256
python3 -B firmware/s36/host/test.py
python3 -B firmware/s36/host/ram.py
python3 -B firmware/s36/host/irq_stack.py
python3 -B firmware/s36/tests/suite.py --jobs 5 --extra
python3 -B emulation/run.py --build s36 --test
~~~
