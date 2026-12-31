"""Build a deterministic ML translation pack from the checked-in Fusion Pixel glyph subset."""
from pathlib import Path
import argparse
import hashlib
import struct

ROOT = Path(__file__).resolve().parents[1] / "firmware"
HEADER = struct.Struct("<7I")
GLYPH = struct.Struct("<18H")
RECORD = struct.Struct("<II")
MAGIC = 0x31485A4D
SOURCE_SHA256 = "03f7c21d84b55b2e9a9da20d050938525f6ae32e83fdfbad5597a3de5159c122"


def read_labels(path):
    labels = {}
    for num, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        key, _, value = line.replace(r"\n", "\n").partition("|")
        if not key or not value or key in labels or "\x00" in line:
            raise ValueError(f"{path}:{num} invalid or duplicate entry")
        labels[key] = value
    return labels


def extra_labels(mode):
    if mode=="s31":
        yield from extra_labels("s30a")
        yield ROOT / "s31/labels.txt"
        return
    if mode=="s30a":
        yield from extra_labels("s30")
        yield ROOT / "s30/remote/remote-labels.txt"
        return
    if mode=="s30":
        yield from extra_labels("link")
    elif mode=="link":
        yield from extra_labels("s29a")
    if mode=="s29a":
        yield from extra_labels("s29")
    if mode=="s29":
        yield from extra_labels("s28")
    if mode in ("s23","s24","s25","s26","s27","s28"):
        yield from extra_labels("s20")
    if mode == "s20":
        yield from extra_labels("s19")
    if mode == "s19":
        yield from extra_labels("s18")
    if mode == "s18":
        yield from extra_labels("s17")
    if mode == "s17":
        yield from extra_labels("s16")
    if mode == "s16":
        yield from extra_labels("s15")
    if mode == "s15":
        yield from extra_labels("s14")
    if mode == "s14":
        yield from extra_labels("s13")
    if mode == "s13":
        yield from extra_labels("s12")
    if mode == "s12":
        yield from extra_labels("s11")
    if mode == "s11":
        yield from extra_labels("s10")
    if mode == "s10":
        yield from extra_labels("s8")
    if mode == "s8":
        yield from extra_labels("s6")
    if mode == "s6":
        yield from extra_labels("s5")
    if mode == "s5":
        yield from extra_labels("s4")
    if mode == "s4":
        yield from extra_labels("s3")
    if mode == "s3":
        yield ROOT / "studio/menu-labels.txt"
    yield from sorted((ROOT / mode).glob("*-labels.txt"))


def build(mode="camera"):
    src = (ROOT / "assets/zh_cn.bin").read_bytes()
    if hashlib.sha256(src).hexdigest() != SOURCE_SHA256:
        raise ValueError("Unexpected base glyph file")
    _, _, _, _, ng, _, glyph_offset = HEADER.unpack_from(src)
    glyphs = src[glyph_offset:glyph_offset + GLYPH.size * ng]
    available = {chr(cp) for cp, advance, *_ in GLYPH.iter_unpack(glyphs) if 0 < advance <= 12}
    if len(available) != ng:
        raise ValueError("Invalid glyph widths")
    labels = read_labels(ROOT / "assets/zh_cn.txt")
    labels.update(read_labels(ROOT / "labels.txt"))
    if mode in ("studio","s3","s4","s5","s6","s8","s10","s11","s12","s13","s14","s15","s16","s17","s18","s19","s20","s23","s24","s25","s26","s27","s28","s29","s29a","link","s30","s30a","s31"):
        for path in extra_labels(mode):
            labels.update(read_labels(path))
        records = list(GLYPH.iter_unpack(glyphs))
        records.extend(GLYPH.iter_unpack((ROOT / ("s20" if mode=="s23" else "s28" if mode in ("s29","s29a","link","s30","s30a","s31") else mode) / "extra.glyphs").read_bytes()))
        records.sort()
        if len({g[0] for g in records}) != len(records):
            raise ValueError("Duplicate Studio glyph")
        glyphs = b"".join(GLYPH.pack(*g) for g in records)
        ng = len(records)
        available = {chr(g[0]) for g in records}
    missing = {c for label in labels.values() for c in label if ord(c) >= 128} - available
    if missing:
        raise ValueError("Missing font glyphs: " + "".join(sorted(missing)))
    pos = HEADER.size + RECORD.size * len(labels)
    strings_at = pos + len(glyphs)
    pool = bytearray()
    index = bytearray()
    for key, value in sorted(labels.items()):
        k = strings_at + len(pool)
        pool.extend(key.encode() + b"\0")
        v = strings_at + len(pool)
        pool.extend(value.encode() + b"\0")
        index.extend(RECORD.pack(k, v))
    header = HEADER.pack(MAGIC, 2, strings_at + len(pool), len(labels), ng, HEADER.size, pos)
    return header + index + glyphs + pool


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mode", choices=["camera", "qemu", "studio", "s3", "s4", "s5", "s6", "s8", "s10", "s11", "s12", "s13", "s14", "s15", "s16", "s17", "s18", "s19", "s20", "s23", "s24", "s25", "s26", "s27", "s28", "s29", "s29a", "link", "s30", "s30a", "s31"], default="camera")
    args = parser.parse_args()
    data = build(args.mode)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print("Language pack: %d bytes, %d entries, %d glyphs" % HEADER.unpack_from(data)[2:5])
