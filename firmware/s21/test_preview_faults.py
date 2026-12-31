#!/usr/bin/env python3
"""Run in WSL with python3 -B firmware/s21/test_preview_faults.py.

The host test reads the offline S15 IMG_3089 pair. The card is simulated
entirely in process memory. The host executable is temporary.
"""
from pathlib import Path
import subprocess
import tempfile


def main():
    source = Path(__file__).resolve().with_suffix(".c")
    with tempfile.TemporaryDirectory(prefix="studio-preview-") as directory:
        binary = Path(directory) / "test-preview"
        subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-I",str(source.parent.parent/"s20"),"-fno-strict-aliasing",
                        "-fno-omit-frame-pointer", "-no-pie", source, "-o", binary], check=True)
        subprocess.run([binary], cwd=source.parents[2], check=True)


if __name__ == "__main__":
    main()
