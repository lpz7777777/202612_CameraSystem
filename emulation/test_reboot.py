"""Check that ML auto-saves the selected language on a temporary virtual SD."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import run


def check_persistence(folder, screenshots):
    run.make_card(folder, run.BUILDS["zh"])
    sd = folder / "sd.img"
    with sd.open("rb") as f:
        start = int.from_bytes(f.read(512)[454:458], "little") * 512
    # Only this disposable image persists across the three boots. No host
    # devices are mounted, and the entire work directory is temporary.
    args = [run.QEMU, "-M", "700D,firmware=boot=1",
            "-drive", "if=sd,file=sd.img,format=raw",
            "-drive", "if=ide,file=cf.img,format=raw,snapshot=on",
            "-serial", "null", "-nic", "none", "-monitor", "stdio", "-display", "none"]
    rows = slice(2160 * 50, 2160 * 385)
    expected = None
    first = None
    for n in (1, 2, 3):
        with tempfile.TemporaryFile() as log, subprocess.Popen(
                args, cwd=folder, stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL, stderr=log) as proc:
            try:
                run.start_camera(proc, folder, log, False)
                run.press(proc, "delete", 1.5)
                if n == 1:
                    run.press(proc, "right", 1.1)
                    for _ in range(3):
                        run.press(proc, "left")
                current = run.frame(proc, folder)
                run.save_png(current, screenshots / f"{n}-start.png")
                if n == 1:
                    first = current[rows]
                elif current[rows] != expected:
                    raise RuntimeError(f"第 {n} 次启动未恢复上次的菜单画面")
                if n < 3:
                    run.press(proc, "spc", 1)
                    changed = run.frame(proc, folder)
                    run.save_png(changed, screenshots / f"{n}-after.png")
                    expected = changed[rows]
                    if sum(x != y for x, y in zip(expected, current[rows])) < 15000:
                        raise RuntimeError("SET 未切换语言")
                elif current[rows] != first:
                    raise RuntimeError("第 3 次启动后中文画面与初次不一致")
                run.press(proc, "delete", 1.5)
                run.press(proc, "f10", 0.4)
                if proc.wait(timeout=10) != 0:
                    raise RuntimeError("模拟器未正常关机")
            finally:
                if proc.poll() is None:
                    proc.kill()
        cfg = subprocess.check_output([run.MCOPY.parent / "mtype", "-i", f"{sd}@@{start}",
                                       "::ML/SETTINGS/MAGIC.CFG"])
        # The default (Chinese) is omitted by ML when writing the config.
        entries = [v.strip() for k, _, v in (s.partition(b"=") for s in cfg.splitlines())
                   if k.strip() == b"menu.language"]
        if entries != ([b"0"] if n == 1 else []):
            raise RuntimeError(f"第 {n} 次关机后语言配置不正确")
        print(f"第 {n} 次开关机及配置检查通过", flush=True)


def main():
    libs = run.HOME / "local/usr/lib/x86_64-linux-gnu"
    os.environ.update(LD_LIBRARY_PATH=f"{libs}:{libs}/pulseaudio", SDL_AUDIODRIVER="dummy",
                      QEMU_AUDIO_DRV="none")
    root = run.PROJECT / "private/emulation"
    root.mkdir(parents=True, exist_ok=True)
    screenshots = Path(tempfile.mkdtemp(prefix="reboot-", dir=root))
    print(f"截图目录  {screenshots}", flush=True)
    with tempfile.TemporaryDirectory(prefix="save-test-", dir=run.HOME) as temp:
        folder = Path(temp)
        (folder / "700D").mkdir()
        for name, size in (("ROM1.BIN", 16), ("SFDATA.BIN", 8)):
            run.check_file(run.ROM / name, size * 1024**2)
            shutil.copyfile(run.ROM / name, folder / "700D" / name)
        os.environ["QEMU_EOS_WORKDIR"] = temp
        check_persistence(folder, screenshots)


if __name__ == "__main__":
    main()
