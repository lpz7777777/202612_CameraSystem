#!/usr/bin/env python3
"""Compare a finished Studio CR2 with its unmodified backup and developed JPG.

Read-only, no image decoders needed. Pass the new DCIM/.../IMG_....CR2.
Use --original and --jpeg for copies stored outside the original card layout.
"""
import argparse
import hashlib
from pathlib import Path
import struct

from cr2_preview_probe import jpeg_frame, parse, require


def verify(original, developed, result):
    spans, length_field = parse(original)
    offset, end = spans[3]
    require(end == len(original) and length_field == 122 and
            struct.unpack_from("<HHI", original, 90) == (0x111, 4, 1),
            "Unsupported original CR2 structure")
    require(jpeg_frame(developed)[0] == (0xc0, 5184, 3456, 8, (33, 17, 17)),
            "Unexpected JPEG geometry or subsampling")
    require(original[1776:3312] == developed[1678:3214] and
            original[924:944] == developed[850:870] and
            original[684:687] == developed[610:613], "Mixed shot metadata")
    pos = 2
    while pos + 4 <= len(developed) and developed[pos] == 255 and 224 <= developed[pos+1] <= 239:
        pos += 2 + int.from_bytes(developed[pos+2:pos+4], "big")
    require(developed[pos:pos+2] == b"\xff\xdb", "Expected JPEG quantization tables")
    start = (end + 3) & ~3
    length = 2 + len(developed) - pos
    require(len(result) == start + length, "Unexpected output size")
    require(struct.unpack_from("<I", result, 98)[0] == start and
            struct.unpack_from("<I", result, length_field)[0] == length,
            "Wrong preview location or byte count")
    a, b = memoryview(original), memoryview(result)
    require(a[offset:end] == b[offset:end], "RAW sensor stream changed")
    for first, last in [(0, 98), (102, 122), (126, offset)]:
        require(a[first:last] == b[first:last], "Unexpected change to original metadata or images")
    require(result[end:start+2] == bytes(start-end) + b"\xff\xd8" and
            b[start+2:] == memoryview(developed)[pos:], "Preview does not match DCIM JPEG")
    return start, length, hashlib.sha256(b[offset:end]).hexdigest()


def read(path, max_mib):
    require(0 < path.stat().st_size <= max_mib * 1024**2, f"Unexpected size of {path}")
    return path.read_bytes()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cr2", type=Path)
    cli.add_argument("--original", type=Path)
    cli.add_argument("--jpeg", type=Path)
    args = cli.parse_args()
    target = args.cr2.absolute()
    if not args.original and target.parent.parent.name.upper() != "DCIM":
        cli.error("Pass a DCIM/<folder>/<file>.CR2 or specify --original")
    source = args.original or target.parents[2]/"ML/FILM/BACKUP"/target.parent.name/target.name
    jpeg = args.jpeg or target.with_suffix(".JPG")
    try:
        start, length, digest = verify(read(source, 64), read(jpeg, 40), read(target, 105))
    except (ValueError, KeyError, OSError, struct.error) as err:
        cli.error(str(err))
    print(f"PASS {target.name} | main JPEG at {start}, {length} bytes | RAW SHA256 {digest}")
    print("Original bytes preserved except the two IFD0 fields. Appended preview matches JPEG.")


if __name__ == "__main__":
    main()
