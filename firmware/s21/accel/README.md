# S21 机内显影加速

保留 S20 的 jstream 接口、全分辨率、采样方式、量化表、APP 元数据和 EXIF IFD1 缩略图处理。加速代码仅在 IJG 临时源码目录和新建的调色编译单元内生成。历史源码与 S11 配方包保持原样。正式构建由 tools/build.sh 在本目录构建完成后运行 [调色校准](../experiment/README.md)。

- JPEG 解码沿用 IJG 的标记与重启处理，普通熵字节用三字节快速补充。低频限于 2×2 角部时，保留 ISLOW 两次定点舍入，省掉乘零项。
- 编码时删除原自制回放器用过的额外逐块缩略采样。ARM 发码器保留连续 400 字节的入口约束，失败时不提交游标，仍走 IJG 通用途径。
- RGBY 转换与高光提取按八像素处理。七行锐化窗口用两个十六位累加值共用一个寄存器。每像素保留三次相同的伪随机采样，整段无光晕时省掉读取全零数组的操作。
- C 参考与 ARM 路径均支持非整组宽度。以 5184 × 3456 实拍检查，调色内存 1,047,568 字节，JPEG 实际使用 232,832 至 233,352 字节，小于 256 KiB 的紧凑工作区。

## 验证数据

三张实拍原片取自 S20 本地归档。单独启用加速的 ARM 输出与 S20 机身成片逐字节一致。加入校准后，ARM 输出与 S21 主机 C 参考逐字节一致，包含重新处理的 EXIF 缩略图。以下数据为 Unicorn 基本块入口累计的 ARM 指令数估算，涵盖缩略图、整张 JPEG 编解码和调色。此结果没有测量卡读写、任务调度、存储器等待或实机耗时。

| 编号 | S20 | S21 加速及校准 | 减少 |
|---|---:|---:|---:|
| 3100 Portra 400 | 6,397,883,933 | 5,806,061,696 | 9.25% |
| 3101 Superia | 5,698,413,765 | 5,156,282,345 | 9.51% |
| 3102 CineStill | 5,584,458,416 | 5,041,808,884 | 9.72% |

## 复测

需要本机 WSL 的编译环境、S20 构建与私有实拍归档。前半部分检查 90 组 JPEG、2,880 组发码输入、十款胶片、断点恢复和工作区边界。启用校准后再测试主机与 ARM 结果、非默认 BIN 回退。第二部分使用归档原片生成私有参考图。

~~~bash
source ~/ml700d-work/env.sh
cd firmware/s21/accel
d=$(mktemp -d)
bash link.sh "$d"
python3 -B check.py "$d" jpeg
python3 -B check.py "$d" tables
python3 -B coefficients.py "$d"
SANITIZE=1 python3 -B check.py "$d" color
bash ../experiment/golden.sh 3100 3101 3102
for n in 3100 3101 3102; do
    python3 -B profile.py "$d" "$n" s20
    python3 -B profile.py "$d" "$n" s21
done
bash link.sh "$d" --calibrated
SANITIZE=1 python3 -B check.py "$d" color --calibrated
for n in 3100 3101 3102; do
    python3 -B profile.py "$d" "$n" s21 --calibrated
done
~~~

This software is based in part on the work of the Independent JPEG Group.
