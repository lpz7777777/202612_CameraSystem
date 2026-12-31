# Studio S29.2 · USB 联机开发

[调试中心](../studio-link/Start.cmd) · [电脑端说明](../studio-link/README.md) · [机身实现](../firmware/link/README.md) · [验证与限制](../private/organization/link-tests/README.md) · [S29.2 实机记录](../private/organization/s29b-field/README.md)

本机已通过日志下载、37 项备份和比对、暂存回读、单个说明文件的安装与恢复。推荐日常只用 Read。机身实际更新启动程序和胶片配方还需另测。

## 首次只读连接

1. EOS 700D 原厂 1.1.5，装好本次卡再开机。先不接线。在拍照 M 或 Av 档待机，退出回放和实时取景。等队列清空。
2. 垃圾桶键打开快捷菜单，向左三次到「调试」。选择第 4 行「USB 联机」，按一次 SET 看到 **Read**。下方「USB 更新」不是开关。再按垃圾桶退出到拍摄页。
3. 电脑先退出 EOS Utility、照片导入、直播等可能占用相机的程序。用能传数据的 [Mini-B 5 针线](https://tethertools.com/camera/canon-eos-rebel-t5i/)连接机身 DIGITAL 端口和电脑。线材可参考 [佳能的 EOS 700D 连接说明](https://asia.canon/en/support/8201785800)。联机授权在开启后持续 10 分钟，超时或重启需要重新按 SET。
4. 双击 [Start.cmd](../studio-link/Start.cmd)，点「连接相机」。先用 WPD，驱动不支持时先停止轮询再选 WIA。初始页面来自电脑上最近一次校验通过的下载记录，缺少时显示旧版 Gold 200 五张样本。看到版本、机身状态和授权倒计时才能确认联机。
5. 点「下载日志」核对最新编号与任务。要回放、拍摄或重新授权时先停止轮询，等传输结束再拔线。接线实测按 PLAY 无反应，半按也没有报告忙。电脑关闭会话不会立即撤销机身授权。用完可在机身将「USB 联机」切到 OFF 或正常关机。

![机身授权位置](../private/organization/link-tests/ptp/boot-5027f238/read.png)

## 后续迭代

先阅读[程序和配方更新步骤](../studio-link/README.md)及[实机记录](../private/organization/link-tests/README.md)。写入授权与安装确认分开。命令不提供任意路径、内存读写、安装或重启。只有本机生成、来源明确并经核对的构建才应使用。数据线不能解决程序无法启动时的恢复问题。

**风险**　卡内文件切换依赖 FAT 多次改名，断电无法保证原子恢复。使用充足电量，保留读卡器和完整备份，不要在安装时拍摄、关机、拔电池或开卡舱。若出现 Use reader 或无法启动，停止写入，取卡检查。更新不会刷机身 ROM。

## 回退到 S29.1

[更新前快照](../private/backups/before-s29b-20261222-1109/) · [变更清单](../private/backups/before-s29b-20261222-1109-verified.json) · [程序回退包](../private/rollback/restore-S29a-20261222/) · [照片清单](../private/organization/s29b-photo-backup.json)

读卡器回退时按目录覆盖回退包的 23 项程序文件，核心和符号表要配套。核对 Before 哈希，保留当前照片、设置、日志及 ML/FILM/BACKUP。旧版本没有本次联机功能。日常关闭 JPWatch。上一次佳能另存 M 的机身断言仍未定因，继续暂停在日常拍摄卡上做编辑实验。
