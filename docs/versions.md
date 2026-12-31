# EOS 700D 版本目录

[工程首页](../index.html) · [说明](README.md) · [开发路线](studio-next.md) · [构建](BUILD.md)

同一行对应同一版本。测试使用本机材料。表中空位表示未发现独立入口，早期实现见 [固件说明](../firmware/README.md) 和 [历代说明](history/README.md)。

| 版本 | 使用说明 | 源码与工具 | 构建 | 验证 |
|---|---|---|---|---|
| S39 | [操作与验证](../docs/studio-s39.md) · [硬件研究](../research/s39/README.md) | [机身](../firmware/s39/README.md) · [试验](../firmware/s39/trial.inc) | [清单](../firmware/s39/release.sha256) · [升级](../firmware/s39/transition.py) | [整机回归](../firmware/s39/tests/suite.py) |
| S38.1 | [操作与验证](../docs/studio-s38.md) · [硬件研究](../research/s38/README.md) | [机身](../firmware/s38a/README.md) · [试验](../firmware/s38a/trial.inc) | [清单](../firmware/s38a/release.sha256) · [升级](../firmware/s38a/transition.py) | [整机回归](../firmware/s38a/tests/suite.py) |
| S38 | [操作与验证](../docs/studio-s38.md) · [硬件研究](../research/s38/README.md) | [机身](../firmware/s38/README.md) · [试验](../firmware/s38/trial.inc) | [清单](../firmware/s38/release.sha256) · [升级](../firmware/s38/transition.py) | [整机回归](../firmware/s38/tests/suite.py) |
| S37.1 | [操作与验证](../docs/studio-s37.md) · [硬件研究](../research/s37/README.md) | [机身](../firmware/s37a/README.md) · [CR2 低内存](../firmware/s37a/io/README.md) | [校验](../firmware/s37a/release.sha256) · [升级计划](../firmware/s37a/transition.py) | [整机回归](../firmware/s37a/tests/suite.py) |
| S37 | [操作与验证](../docs/studio-s37.md) · [硬件研究](../research/s37/README.md) | [机身](../firmware/s37/README.md) · [CR2 读写](../firmware/s37/io/README.md) | [校验](../firmware/s37/release.sha256) · [升级计划](../firmware/s37/transition.py) | [整机回归](../firmware/s37/tests/suite.py) |
| S36.1 | [操作与验证](../docs/studio-s36.md) · [硬件研究](../research/s36/README.md) | [机身](../firmware/s36a/README.md) · [调色](../firmware/s36/accel/README.md) | [校验](../firmware/s36a/release.sha256) · [升级计划](../firmware/s36a/transition.py) | [整机回归](../firmware/s36a/tests/suite.py) |
| S36 | [操作与验证](../docs/studio-s36.md) · [硬件研究](../research/s36/README.md) | [机身](../firmware/s36/README.md) · [调色](../firmware/s36/accel/README.md) | [校验](../firmware/s36/release.sha256) · [升级计划](../firmware/s36/transition.py) | [整机回归](../firmware/s36/tests/suite.py) |
| S35.1 | [操作与验证](../docs/studio-s35.md) · [硬件研究](../research/s35/README.md) | [机身](../firmware/s35a/README.md) · [两半幅取样](../firmware/s35a/window.inc) | [校验](../firmware/s35a/release.sha256) · [升级计划](../firmware/s35a/transition.py) | [整机回归](../firmware/s35a/tests/suite.py) |
| S35 | [操作与验证](../docs/studio-s35.md) · [硬件研究](../research/s35/README.md) | [机身](../firmware/s35/README.md) · [文件缓存](../firmware/s35/cache/cache_counts.inc) · [通道观察](../firmware/s35/probe/watch.inc) | [校验](../firmware/s35/release.sha256) · [升级计划](../firmware/s35/transition.py) | [整机回归](../firmware/s35/tests/suite.py) · [缓存回归](../research/s35/cache/check.py) |
| S34 | [操作与验证](../docs/studio-s34.md) · [硬件研究](../research/s34/README.md) | [机身](../firmware/s34/README.md) · [小堆分类](../firmware/s34/heap/heap_owned.inc) · [通道观察](../firmware/s34/probe/watch.inc) | [校验](../firmware/s34/release.sha256) · [升级计划](../firmware/s34/transition.py) | [整机回归](../firmware/s34/tests/suite.py) · [内存回归](../firmware/s34/heap/test_arm.py) |
| S33 | [操作与验证](../docs/studio-s33.md) · [硬件研究](../research/s33/README.md) | [机身](../firmware/s33/README.md) · [小堆](../firmware/s33/heap/README.md) · [硬件观察](../firmware/s33/probe/watch.inc) | [校验](../firmware/s33/release.sha256) · [升级计划](../firmware/s33/transition.py) | [整机回归](../firmware/s33/tests/suite.py) · [内存回归](../firmware/s33/heap/test_arm.py) |
| S32 | [操作与验证](../docs/studio-s32.md) · [硬件研究](../research/s32/README.md) | [机身](../firmware/s32/README.md) · [CR2](../firmware/s32/io/README.md) · [观察](../firmware/s32/probe/watch.inc) | [校验](../firmware/s32/release.sha256) · [升级计划](../firmware/s32/transition.py) | [整机回归](../firmware/s32/tests/suite.py) |
| S31 | [USB 试拍与实机验证](studio-s31.md) | [机身](../firmware/s31/README.md) · [长期许可](../firmware/s31/capture.inc) · [构建](../tools/build.sh) | [校验](../firmware/s31/release.sha256) | [整机回归](../firmware/s31/tests/README.md) |
| S30.2 | [重启后复核与联机调试](studio-s30.md) | [机身](../firmware/s30/README.md) · [暂存诊断](../firmware/s30/recover/apply.py) · [构建](../tools/build_link.sh) | [校验](../firmware/s30/recover/release.sha256) | — |
| S30.1 | [画面调试](studio-s30.md) | [机身](../firmware/s30/README.md) · [电脑端](../studio-link/remote.py) | [校验](../firmware/s30/remote/release.sha256) | 本机留存 |
| S30 | [长期联机](studio-s30.md) | [内核与测试](../firmware/s30/README.md) · [加速研究](../research/s30/README.md) | [校验](../firmware/s30/release.sha256) | 本机留存 |
| S29.2 | [USB 联机](studio-s29b.md) | [核心](../firmware/link/README.md) · [编译](../tools/build_link.sh) · [电脑端](../studio-link/README.md) | [校验](../firmware/link/release.sha256) | 本机留存 |
| S29.1 | [操作](../docs/studio-s29a.md) | [固件](../firmware/s29a/README.md) · [编译](../tools/build_s29a.sh) · [研究](../research/s29a/README.md) | [校验](../firmware/s29a/release.sha256) | — |
| S29 | [操作](../docs/studio-s29.md) | [固件](../firmware/s29/README.md) · [编译](../tools/build_s29.sh) · [研究](../research/s29/README.md) | [校验](../firmware/s29/release.sha256) | — |
| S28 | [操作](../docs/studio-s28.md) | [固件](../firmware/s28/README.md) · [编译](../tools/build_s28.sh) | [校验](../firmware/s28/release.sha256) | — |
| S27 | [操作](../docs/studio-s27.md) | [固件](../firmware/s27/README.md) · [编译](../tools/build_s27.sh) | [校验](../firmware/s27/release.sha256) | — |
| S26 | [操作](../docs/studio-s26.md) | [固件](../firmware/s26/README.md) · [编译](../tools/build_s26.sh) | [校验](../firmware/s26/release.sha256) | — |
| S25 | [操作](../docs/studio-s25.md) | [固件](../firmware/s25/README.md) · [编译](../tools/build_s25.sh) | [校验](../firmware/s25/release.sha256) | — |
| S24 | [操作](../docs/studio-s24.md) · [预览](../previews/s24/README.md) | [固件](../firmware/s24/README.md) · [编译](../tools/build_s24.sh) | [校验](../firmware/s24/release.sha256) | — |
| S23 | [操作](../docs/studio-s23.md) | [固件](../firmware/s23/README.md) · [编译](../tools/build_s23.sh) | [校验](../firmware/s23/release.sha256) | — |
| S22 | [操作](../docs/studio-s22.md) | [固件](../firmware/s22/README.md) · [编译](../tools/build_s22.sh) | [校验](../firmware/s22/release.sha256) | — |
| S21 | [胶片](../docs/film-s21.md) | [固件](../firmware/s21/README.md) | — | — |
| S20 | [胶片](../docs/film-s20.md) | [固件](../firmware/s20/README.md) | — | — |
| S19 | [胶片](../docs/film-s19.md) | [固件](../firmware/s19/README.md) | — | — |
| S18 | [胶片](../docs/film-s18.md) | [固件](../firmware/s18/README.md) | — | — |
| S17 | [胶片](../docs/film-s17.md) | [固件](../firmware/s17/README.md) | — | — |
| S16 | [胶片](../docs/film-s16.md) | [固件](../firmware/s16/README.md) | — | — |
| S15a | — | [固件](../firmware/s15a/README.md) | — | — |
| S15 | [胶片](../docs/film-s15.md) | [固件](../firmware/s15/README.md) · [增量](../tools/apply_s15.py) | — | — |
| S14 | [胶片](../docs/film-s14.md) · [历史](../docs/history/S14.md) | [固件](../firmware/s14/README.md) · [增量](../tools/apply_s14.py) | — | — |
| S13 | [胶片](../docs/film-s13.md) · [历史](../docs/history/S13.md) | [固件](../firmware/s13/README.md) · [增量](../tools/apply_s13.py) | — | — |
| S12 | [胶片](../docs/film-s12.md) · [历史](../docs/history/S12.md) | [固件](../firmware/s12/README.md) · [增量](../tools/apply_s12.py) | — | — |
| S11 | [胶片](../docs/film-s11.md) · [历史](../docs/history/S11.md) | [固件](../firmware/s11/README.md) · [增量](../tools/apply_s11.py) | — | — |
| S10 | [胶片](../docs/film-s10.md) · [历史](../docs/history/S10.md) · [预览](../previews/s10/) | [固件](../firmware/s10/README.md) · [增量](../tools/apply_s10.py) | — | — |
| S9 | [历史](../docs/history/S9.md) · [预览](../previews/s9/) | [固件](../firmware/s9/README.md) · [增量](../tools/apply_s9.py) | — | — |
| S8 | [历史](../docs/history/S8.md) · [预览](../previews/s8/README.md) | [固件](../firmware/s8/) · [增量](../tools/apply_s8.py) | — | — |
| S7 | [历史](../docs/history/S7.md) | [固件](../firmware/s7/) | — | — |
| S6 | [历史](../docs/history/S6.md) | [固件](../firmware/s6/) | — | — |
| S5 | [历史](../docs/history/S5.md) | [固件](../firmware/s5/) | — | — |
| S4 | [历史](../docs/history/S4.md) | [固件](../firmware/s4/) · [增量](../tools/apply_s4.py) | — | — |
| S3 | [胶片](../docs/film-s3.md) · [历史](../docs/history/S3.md) | [固件](../firmware/s3/) · [增量](../tools/apply_s3.py) | — | — |
| S2 | [历史](../docs/history/S2.md) | [固件](../firmware/studio/) · [增量](../tools/apply_studio.py) | — | — |
| ZH1 | [历史](../docs/history/ZH1.md) | — | — | — |
