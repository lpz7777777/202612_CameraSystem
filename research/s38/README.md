# Studio S38 · DIGIC 5 独立编解码

[S38.1 实机结果](../../docs/studio-s38.md) · [交互式实测报告](../../private/organization/s38a-tests/field.html) · [量化与码量](rate/README.md)

项目用三种不同的证据判断进展。电脑模型验证 ARM 队列与参数，原厂缩图验证机身能独立接收图像工作，机内测试验证 Studio 能否在解码和编码之间改变像素。各自的时间只适用于本项工作。

| 路径 | 目的 | 记录 |
|---|---|---|
| 佳能 USB → ReDevelop → ImagePlay | 独立生成原厂 640 × 480 和 1632 × 1088 JPEG | [接口与能力](resize/README.md) · [六次实测](resize/quality.md) |
| Studio → ImagePlay 1 → 专用色块变换 → ImagePlay 7 | 在机内直接提交内存图像、验证像素和服务状态 | [S38](../../firmware/s38/README.md) · [S38.1](../../firmware/s38a/README.md) |
| 原厂双向请求及 R13/W20 | 单次与连续提交、异常恢复和地址范围的电脑端 ARM 验证 | [解码](decode/README.md) |
| 原厂 YuvToDcf 及 R28/W22 | 调用次序、容量、延迟通知与排空 | [编码](encode/README.md) |
| UYVY 及胶片管线 | 将解码后的像素接入现有胶片算法，每次交接 8 行 | [六张图和十款胶片](bridge/README.md) |

5184 × 3456 的 4:2:2 工作图至少需要 35,831,808 字节。若解码和编码分离，两个完整平面合计约 68.34 MiB，另外还需要 JPEG 源、目标、调色和原厂工作区。ARM 控制流已能按这一尺寸建立两组方向相反的描述符，但这件事本身无法证明真实相机有对应的连续空闲空间。

硬件试验的首选路径是原厂管理的 ImagePlay 服务。直接控制 R13/W20 或 R28/W22 仍缺少可靠的异常回收条件。独立编码控制器在模拟中能重复启动，物理中断次序和 FIFO 容量仍需实证。不要让模型报告的成功回调成为拍摄文件的发布条件。

[实机实验目录](../../private/organization/s38-tests/) · [修订版目录](../../private/organization/s38a-tests/) · [后续计划](../../docs/studio-next.md)
