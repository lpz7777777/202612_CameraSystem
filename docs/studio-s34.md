# Studio 700D · S34

[实机记录](../private/organization/s34-tests/README.md) · [构建及回归](../firmware/s34/README.md) · [原厂彩色编解码](../research/s34/README.md) · [下阶段计划](studio-next.md)

## 本机结果

**已安装并核对。** [实拍图表](../private/organization/s34-tests/field.html)可展开查看各通道。六张 Velvia 50 的成片与 CR2 主预览一致。三张普通联机拍摄均值 52.876 秒，S33 对照为 51.367 秒，本轮没有获得可确认的加速。实机新增的小堆占用符合原厂每张三项文件缓存的模型，长时间运行的实际回收点待验证。

## 拍摄

针对佳能 EOS 700D 机身 1.1.5。继续使用原来的十款胶片、原生 PLAY 和 RAW+JPEG 工作流。S34 的成片模块与 S33 完全相同。无须改拍摄设置，普通拍摄不启动高速通道采样。保留显影队列、基础 JPEG 备份、CR2 预览写回和恢复策略。写卡时请等待卡灯熄灭，避免拔卡、拔电。

## 调试

原有 Upload+ 与 Test+ 设置跨正常重启保留。授权之后，接入的电脑可以申请拍照、下载日志和暂存程序。只连接可信电脑。日常无需联机时可在垃圾桶键 → 调试 → USB 试拍关闭 Test+，同时按需关闭 USB 长期。安装仍需机身核码确认。

1. **机身本地对照。** 在打开 Test+ 和 Upload+ 的前提下，开机先不接线，等仪表稳定约 10 秒，单拍一张。看到 LUT OK 后保持开机接线。读取 native 报告的 boot、local、live 三项。关机会清除统计，开机补显影可能影响对应关系。
2. **只看状态。** 在工程根目录运行 `python -B -X utf8 studio-link/bench.py`。只看分类用 `python -B -X utf8 studio-link/sample34.py`。小堆分类遇到短暂变化会显示 valid=false，该点不参与归因。
3. **测量。** [待机窗口](../research/s34/field/idle.py) 不拍照。需要拍摄时使用 [单次采集工具](../studio-link/bench.py)，显式指定 --capture-one、--after 当前文件编号、--film 当前配方编号。仅在需要查看原厂通道时增加 --probe-digic。一次只申请一张，工具不会自动重发快门。测试前收起闪光灯，对准静物，采用单张驱动。电脑工具有 20 KiB 预警和 17 KiB 拒绝门槛。
4. **核验。** 在本地 private/studio-link/samples 中查看 task.json、jpeg.json、heap.json、native.json 和可选的 digic.json。任务 E00 还需核对文件编号、raw、100%、成片长度及 CR2 主预览。若工具意外退出先确认机身编号和任务，避免重复拍摄。

## 硬件进展

[解码](../research/s34/decode/README.md) 已离线执行原厂全图接口的条带请求以及独立缩略图接口。取消后可能在无输出时返回成功，也可能一直等待清空回调。[编码](../research/s34/encode/README.md) 已让原厂控制程序在模型中只读 1728 × 8 小块，限制输出上界并匹配 Studio 的量化和哈夫曼表。输出已满也可能返回成功。日常成片仍用软件显影，实机只观察佳能自身的通道。研究数据不代表实机加速比。
