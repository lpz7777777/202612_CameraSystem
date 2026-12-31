#!/usr/bin/env python3
"""Run in WSL with python3 -B firmware/s20/test_layout.py.

Reads the private, offline S19 snapshot only. GCC produces a temporary
sanitizer build. Check valid and invalid inputs without writing pictures.
"""
from pathlib import Path
import subprocess
import tempfile


def main():
    src = Path(__file__).resolve().parent
    root = src.parents[1]
    files = sorted((root / "private/camera/s19-snapshot/DCIM").rglob("*.CR2"))
    if len(files) != 118:
        raise ValueError("Expected the S19 snapshot with 118 CR2 files")
    paths = [str(path.relative_to(root)) for cr in files for path in (cr, cr.with_suffix(".JPG"))]
    with tempfile.TemporaryDirectory(prefix="studio-layout-") as directory:
        binary = Path(directory) / "check-layout"
        subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-no-pie",
                        src / "test_layout.c", "-o", binary], check=True)
        result = subprocess.run([binary, *paths], cwd=root, capture_output=True, text=True)
        if result.returncode or result.stderr:
            raise RuntimeError(result.stderr or f"Test returned {result.returncode}")
        if "28 matching 1.1.5 pairs, 90 legacy exclusions" not in result.stdout:
            raise RuntimeError("Unexpected distribution of camera firmware versions")
        print(result.stdout, end="")


if __name__ == "__main__":
    main()
