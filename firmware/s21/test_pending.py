#!/usr/bin/env python3
"""Run in WSL with python3 -B firmware/s21/test_pending.py.

Queue files, camera images, property events and power cuts are simulated
entirely in process memory. The host executable is temporary.
"""
from pathlib import Path
import subprocess
import tempfile


def main():
    source = Path(__file__).resolve().with_suffix(".c")
    with tempfile.TemporaryDirectory(prefix="studio-queue-") as directory:
        binary = Path(directory) / "test-queue"
        subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-fno-strict-aliasing",
                        "-fno-omit-frame-pointer", "-no-pie", source, "-o", binary], check=True)
        subprocess.run([binary], cwd=source.parents[2], check=True)


if __name__ == "__main__":
    main()
