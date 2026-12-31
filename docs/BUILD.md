# Studio S39 构建与验证

目标仅为 Canon EOS 700D、佳能固件 1.1.5。下面的步骤在源码仓库根目录执行，只生成电脑上的文件。构建不需要连接相机、插卡或准备机身 ROM。不要将输出目录指向 SD 卡。

## 1. 准备 Ubuntu

原发行版使用 WSL 2、Ubuntu 24.04 x86-64、Python 3.12、Arm GCC 13.2.1、GNU ld 2.42 和 liblz4 1.9.4。请保留仓库的 LF 换行和二进制文件原始字节。脚本校验源文件、生成代码和编译产物，工具链版本也会影响结果。

```bash
sudo apt-get update
sudo apt-get install --no-install-recommends build-essential git curl ca-certificates \
  tar gzip patch zip python3 python3-docutils liblz4-1 \
  gcc-arm-none-eabi binutils-arm-none-eabi libnewlib-dev libnewlib-arm-none-eabi
arm-none-eabi-gcc --version
arm-none-eabi-ld --version
```

[构建脚本](../tools/build_link.sh) 优先使用 `~/ml700d-work/env/usr/bin/` 下的交叉工具链，否则从 `PATH` 查找。历史文档中的 `~/ml700d-work/env.sh` 是开发机的环境配置，采用系统安装时无需该文件。原构建采用 Ubuntu 的 `gcc-arm-none-eabi` 包版本 `15:13.2.rel1-2` 和 `binutils-arm-none-eabi` 包版本 `2.42-1ubuntu1+23`。

## 2. 补齐上游依赖

需要自行下载 [Magic Lantern 源码](https://github.com/reticulatedpines/magiclantern_simplified/tree/ed3e7c0dfacfdeaf3349dee73edf9e3621217462)。请保留下面的短提交号下载地址，GitHub 的压缩包根目录名也参与散列计算。若已有文件，命令只校验。IJG 10 原始源码在 `firmware/s11/jpeg/`，下面也提供缺失时的还原方法。

```bash
set -euo pipefail
mkdir -p vendor
ml=vendor/magiclantern-ed3e7c0df.tar.gz
ijg=firmware/s11/jpeg/jpegsrc.v10.tar.gz
test -f "$ml" || curl -fL --retry 2 -o "$ml" \
  https://codeload.github.com/reticulatedpines/magiclantern_simplified/tar.gz/ed3e7c0df
test -f "$ijg" || curl -fL --retry 2 -o "$ijg" \
  https://www.ijg.org/files/jpegsrc.v10.tar.gz
sha256sum -c <<'SUMS'
d1260b057240966c543e25409c1a704d670fe746934928702ffee21bcd2f6eb4  vendor/magiclantern-ed3e7c0df.tar.gz
8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5  firmware/s11/jpeg/jpegsrc.v10.tar.gz
SUMS
```

S39 使用已有的语言资源、字形、仪表图块和十款胶片数据。无需下载原厂升级包、原版魔灯安装包或字体。只有重新提取中文点阵时才需要下列字体包、fontTools 和 Pillow。生成步骤见[资源工具](../tools/README.md)。

```bash
test -f vendor/fusion-pixel-sc-5.3.1.tgz || curl -fL --retry 2 \
  -o vendor/fusion-pixel-sc-5.3.1.tgz \
  https://registry.npmjs.org/@fontsource/fusion-pixel-12px-proportional-sc/-/fusion-pixel-12px-proportional-sc-5.3.1.tgz
echo '89bd231e96ab983ee2c5a0c88e622a9b283e96fd5ec9da65ee7928b4f23b6def  vendor/fusion-pixel-sc-5.3.1.tgz' | sha256sum -c -
```

魔灯及中文补丁、Fusion Pixel 和 DejaVu 的来源与许可见 [NOTICE](../firmware/NOTICE.md)。JPEG 部分基于 Independent JPEG Group 的工作，详见 [IJG 原始说明](../firmware/s11/jpeg/IJG.txt)和[临时源码修改说明](../firmware/s11/jpeg/README.md)。S39 另外在临时编译树中应用[内核优化](../firmware/s39/kernel/)。

## 3. 构建并核对 87 个文件

```bash
set -euo pipefail
export SOURCE_DATE_EPOCH=1797908400
unset STUDIO_BANK STUDIO32_PILOT STUDIO33_PILOT
bash tools/build.sh s39
cmp firmware/s39/release.sha256 build/700D.115-s39.sha256
(cd build/700D.115-s39 && sha256sum -c ../../firmware/s39/release.sha256)
```

默认产物位于 `build/700D.115-s39/`，包含 `autoexec.bin` 和配套 `ML/`。成功后 `~/ml700d-work/s39.path` 指向本次解压、打补丁并编译后的源码树。失败时按终端显示的本次路径检查 `make.log` 或 `watch.log`。构建器会复制到已有目录，核查纯净内容时请另选一个全新路径。

```bash
out=$(mktemp -d)/s39
bash tools/build.sh s39 "$out"
cmp firmware/s39/release.sha256 "$out.sha256"
(cd "$out" && sha256sum -c "$OLDPWD/firmware/s39/release.sha256")
```

自定义输出不会刷新 `s39.path`。如果出现 `unreviewed codec` 或散列不符，先核查归档、换行、交叉工具链及环境覆盖项。不要用重新生成锁定头或覆盖发布清单来跳过核对。

## 4. 测试所需材料

Windows 可在源码根目录执行 `python -B -X utf8 -m unittest discover -s studio-link` 检查联机工具。无本机留档时，离线界面使用明确标注的合成演示数据。测试中的说明文件由原始输入拼接，继续核对 S29.2 的固定 SHA-256。

| 检查 | 额外条件 |
|---|---|
| `python3 -B firmware/s39/host/test.py` | 对照 S36.1 与 S39 的生成源码。需先按默认路径分别完成 `bash tools/build.sh s36a` 和 `bash tools/build.sh s39`。使用主机 GCC、ASan、UBSan，不接相机。 |
| `python3 -B firmware/s39/host/ram.py` | 需保留 S38.1 和 S39 的 ELF 与工作树，前者用 `bash tools/build.sh s38a` 生成。ARM 测试需 `python3-pyelftools` 和 `python3-unicorn`。 |
| `python3 -B firmware/s39/transition.py plan` | 仅比较 S38.1 和 S39 默认发布目录及清单。此处只使用离线的 `plan`。 |
| `python3 -B emulation/run.py --build s39 --test` | 需另备 [EOS QEMU 环境](../emulation/README.md)、虚拟卡模板和自己机身的 `private/rom/ROM0.BIN`、`ROM1.BIN`、`SFDATA.BIN`。 |
| `firmware/s39/tests/suite.py` | 除仿真环境、S38.1 和 S39 工作树外，拍照恢复用例依赖本地 S28 卡样本及票据。 |
| `firmware/s39/host/irq_stack.py`、`host/band.sh` | 分别依赖历史 S35 测试程序、S36 调色参考代码及实拍样本。 |
| `firmware/s39/tests/verify.py`、`research/s39/report.py` | 复查本地构建、模拟器和实机记录。完整证据保存在开发机的 `private/`，仅克隆仓库无法重建这批实机结果。 |

机身调试及读写命令独立于构建和离线检查，范围见 [S39 机身实现](../firmware/s39/README.md)。没有实机样本时，可先完成第 3 节的发布清单核对。
