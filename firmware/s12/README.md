# S12 · 拍摄优先的显影队列

[操作与限制](../../docs/film-s12.md) · [S11](../s11/README.md) · [叠加脚本](../../tools/apply_s12.py)

## 处理流程

- [捕捉新照片](lab_shot.inc)　先核实未来 32 个 DCF 路径空闲，拍摄作业开始时记录当时的胶卷编号。拍摄编号和作业结束信号可先后到达，最后一次作业有 3.5 秒补报窗口。按原先不存在的名字逐个核对，保留同一作业跨多个编号的记录。不会扫描整个相册回填历史照片。
- [队列与读写](lab.inc)　单个低优先级工作线程处理当前照片，另有 32 个等待位置。JPEG 输入和输出缓存按可用普通堆空间选择 8、16 或 32 KiB。保留写后重读、整文件校验、JPEG 首尾检查和两个阶段的改名。照片风格和两轴偏移在快门前就由装卷流程设置。BACKUP 保留这份最初的胶片 JPEG，DCIM 同名文件是增强结果。
- [暂停与恢复](pause.inc)　半按、拍摄和回放以行为边界暂停。进入需要释放内存的佳能界面时，保留普通堆的 JPEG 状态、输入输出位置与任务栈中的控制信息，将滤镜工作区的数据部分临时写到 OUT。恢复时重新创建指针，只读回像素和滤镜历史并校验。CTX 不含指针，也不跨关机使用。退出时清理临时文件。成片发布继续使用 S11 的备份与回滚策略。
- [回放](play.inc)　待机按 PLAY 从本次开机的最近 32 条成功记录读取路径、大小、卷号和校验值。核实 JPEG 后以 1/8 解码再适配至内屏 648×432 区域。查看器拦截对底层照片的误操作。无有效显示页时直接保留佳能回放，不对未知显存写入。原厂回放可显示另一张照片或 RAW 内嵌预览，未强制修改佳能的选择。
- [颜色处理](color/README.md)与 [JPEG](jpeg/README.md)　保留十张原始 33³ LUT，全分辨率逐像素处理。用邻近节点和残差补偿、亮度查表与较低分辨率的光晕掩膜减少处理时间。全尺寸保留锐化和颗粒。对照 S11，一张实拍照片十卷测试中，各卷输出的平均通道差最大约 0.53/255，99% 分位最高为 3/255。该对照在 JPEG 再编码前进行。编码器和解码器单独测试时保留精确整数 DCT。

## 验证记录

1. [整机回归](../../private/emulation/700D-iygaye25/)验证开机、切页、装卷和实时取景。[菜单显影](../../private/emulation/s12-develop-yoo80tpp/)验证十卷、重复处理、缺失配方、损坏输入和恢复。
2. [S11 自动](../../private/emulation/s11-auto-t8xs98tk/)和 [S12 自动](../../private/emulation/s12-auto-1g__4bo4/)在同一台电脑使用同一类 5184×3456 合成色卡及 Gold 200 配方。从仪表开始轮询到完成分别约 20.3 秒和 8.5 秒，轮询间隔约 0.6 秒。这是一次仿真对照，不能预测实机耗时。独立 ARM 测试的全图 JPEG 编解码指令数降低 22.01%，颜色内核在本版 O2 编译下的稳态测试减少约 39%–41%。
3. [排队和断点测试](../../private/emulation/s12-queue-1ei5dvti/)在第一张处理到 13% 时插入第二次作业，切换到 Portra 400，模拟多文件、迟到的最终编号和一次需要释放内存的暂停。四张完成，原先存在的第 3 号未修改，基础图四份均逐字节一致。首张与未暂停版的 SHA-256 同为 `8BA6DDBBADC5A2D6842C9C0B58D4F591A5B55BE4C54636F28EDCC07FD9C3EFA3`。最终改名失败、备份重名或无法更新缩略图时，原件保留，无残余临时输出。
4. 拍摄与排队测试在一次性编译树注入作业、快门文件和模式切换信号，测试钩子未进入正式版。仿真机没有物理传感器，其原厂回放没有可用的 YUV 页。查看器用临时测试页验证了成片读取、拦截删除和还原显示页。真实相机的缓存刷新、连拍性能、屏幕时序及处理耗时仍需实测。

## 复现

在项目根目录的 WSL 环境运行。重新构建前另存本地发布版，以保持写卡记录可比。自动化测试使用一次性虚拟卡。先运行自动测试，把下段中的示例目录换成该次实际输出，即可比较恢复前后的准确性。

```bash
source ~/ml700d-work/env.sh
bash tools/build.sh s12
python3 -B tools/arm_test.py --s12
python3 -B emulation/run.py --build s12 --test
python3 -B emulation/s12_develop.py
python3 -B emulation/s12_auto.py --side 864 --timeout 120
python3 -B emulation/s12_queue.py --viewer --baseline private/emulation/s12-auto-1g__4bo4/DCIM/100CANON/IMG_0001.JPG
for failure in publish existing exif; do
    python3 -B emulation/s12_auto.py --side 48 --fault "$failure"
done
bash firmware/s12/jpeg/tests/run.sh --host-only
```

`autoexec.bin` 的 SHA-256 为 `859CE41FE6AE348731515F18F0FC278C9447F759704B87407CA088E5FC8554C5`。本版沿用 S11 的配方文件及 IJG 源包。如果要更换配方，请参考 [S11 数据格式](../s11/color/README.md)。

this software is based in part on the work of the Independent JPEG Group
