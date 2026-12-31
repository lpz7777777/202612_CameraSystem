#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run S3 or S6 film state-machine tests with stock ML source on a Linux host."""

import argparse
import hashlib
import subprocess
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
ARCHIVE = PROJECT / "vendor" / "magiclantern-ed3e7c0df.tar.gz"
SHA256 = "d1260b057240966c543e25409c1a704d670fe746934928702ffee21bcd2f6eb4"
PREFIX = "magiclantern_simplified-ed3e7c0df/"


def source_part(text, begin, end):
    start = text.index(begin)
    return text[start:text.index(end, start)]


def prepare(folder):
    """Use actual upstream callbacks without compiling the DryOS runtime."""
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != SHA256:
        raise SystemExit("Unexpected Magic Lantern source archive, check vendor/")

    with tarfile.open(ARCHIVE, "r:gz") as archive:
        def read(path):
            with archive.extractfile(PREFIX + path) as source:
                return source.read().decode("utf-8")

        for path in ("src/menu.h", "src/picstyle.h", "src/shoot.h", "src/notify_box.h",
                     "platform/700D.115/gui.h"):
            (folder / Path(path).name).write_text(read(path), encoding="utf-8")

        shoot = read("src/shoot.c")
        controls = [
            source_part(
                read("src/picstyle.c"),
                "int get_prop_picstyle_from_index",
                "PROP_HANDLER(PROP_PICTURE_STYLE)",
            ),
            source_part(
                shoot,
                "const char* get_picstyle_name(int raw_picstyle)",
                "const char* get_picstyle_shortname(int raw_picstyle)",
            ),
            source_part(shoot, "static void\npicstyle_toggle(", "#ifdef FEATURE_REC_PICSTYLE"),
            source_part(
                read("src/lens.c"),
                "void lens_set_wbs_gm",
                "// Functions to change camera settings during bracketing",
            ),
        ]
        (folder / "ml_controls.inc").write_text("\n".join(controls), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanitize", action="store_true", help="Enable host ASan and UBSan")
    parser.add_argument("--version", choices=("s3", "s6"), default="s3")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ml-film-") as temp:
        folder = Path(temp)
        prepare(folder)
        flags = [
            "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
            "-iquote", str(folder),
        ]
        if args.version == "s6":
            flags.extend(["-DS6_FILM", "-iquote", str(PROJECT / "firmware" / "s6" / "src")])
        # S6 deliberately retains the S3 stock IDs and recipe data.
        flags.extend(["-iquote", str(PROJECT / "firmware" / "s3" / "src")])
        if args.sanitize:
            flags.extend(["-O1", "-g", "-fsanitize=address,undefined",
                          "-fno-sanitize-recover=all", "-fno-omit-frame-pointer", "-no-pie"])
        else:
            flags.append("-O2")
        binary = folder / "film_test"
        subprocess.run(["gcc", *flags, str(HERE / "test_film.c"), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True, cwd=folder, timeout=30)


if __name__ == "__main__":
    main()
