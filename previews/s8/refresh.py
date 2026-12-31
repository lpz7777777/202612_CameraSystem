"""Copy unmodified 720×480 S8 QEMU frames into the static preview."""
import argparse
import struct
from pathlib import Path
from shutil import copyfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Output of emulation/s8_dashboard_test.py --save")
    folder = parser.parse_args().source.resolve(strict=True)
    target = Path(__file__).resolve().parent / "screens"
    # The initial dashboard frame at f/2.8 is identical to the one at
    # the end of the partial redraw test. Use the former as thumbnail.
    names = [f"{code}{suffix}.png" for code in "ACE"
             for suffix in ("", "-partial-f1.4-auto", "-partial-f5.6", "-partial-f16")]
    names += [f"C-stock-{index:02d}.png" for index in range(10)]
    for name in names:
        with (folder / name).open("rb") as source:
            header = source.read(24)
        if (header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR"
                or header[16:] != struct.pack(">II", 720, 480)):
            raise ValueError(f"Expected a 720x480 PNG: {name}")
    target.mkdir(exist_ok=True)
    for name in names:
        copyfile(folder / name, target / name)
    print(f"Copied {len(names)} unmodified S8 frames to {target}")


if __name__ == "__main__":
    main()
