#!/usr/bin/env python3
"""Read-only EOS 700D CR2 structure and in-memory codec probe.

Only reads named files. No photo output path, drive operations, or temp images.
--jpeg must be a developed S18-style JPEG of the same photo. In this mode
the fixed-size bytearray exists only for an isolated decoder compatibility test.
This is not a general TIFF parser or a camera-side writer.
"""
import argparse
import hashlib
import io
import math
from pathlib import Path
import struct


def require(ok, message):
    if not ok:
        raise ValueError(message)


def jpeg_frame(data):
    """Single baseline or lossless stream. Return its SOF and first scan."""
    require(data[:2] == b'\xff\xd8' and data[-2:] == b'\xff\xd9', "Missing SOI/EOI")
    pos, frame = 2, None
    while pos + 4 <= len(data):
        prefix, marker, size = struct.unpack_from(">BBH", data, pos)
        end = pos + 2 + size
        require(prefix == 255 and size >= 2 and end <= len(data), "Malformed JPEG segment")
        if marker in (0xc0, 0xc3):
            bits, h, w, n = struct.unpack_from(">BHHB", data, pos + 4)
            require(size == 8 + 3*n, "Bad component count")
            frame = (marker, w, h, bits, tuple(data[pos+11:end:3]))
        if marker == 0xda:
            require(frame is not None, "Missing SOF")
            return frame, end
        pos = end
    raise ValueError("No JPEG scan")


def parse(data):
    """Require the precise 700D single-strip layout observed in our samples."""
    require(data[:4] == b'II*\0' and data[8:12] == b'CR\x02\0', "Expected little-endian CR2 v2.0")
    def u32(at):
        return struct.unpack_from('<I', data, at)[0]

    offset = u32(4)
    spans, length_pos = [], None
    for idx in range(4):
        require(offset and (idx != 3 or u32(12) == offset), "Unexpected IFD chain")
        count = struct.unpack_from('<H', data, offset)[0]
        end = offset+2+12*count
        require(end+4 <= len(data), "Invalid IFD")
        tags = {}
        for pos in range(offset+2, end, 12):
            tag, kind, number, value = struct.unpack_from('<HHII', data, pos)
            require(tag not in tags, "Duplicate tag")
            tags[tag] = (kind, number, value, pos+8)
        if idx == 0:
            kind, size, model, _ = tags[0x110]
            require(kind == 2 and data[model:model+size].rstrip(b'\0') == b'Canon EOS 700D',
                    "Wrong model")
            length_pos = tags[0x117][3]
        start_tag, size_tag = (0x201, 0x202) if idx == 1 else (0x111, 0x117)
        require(tags[start_tag][:2] == tags[size_tag][:2] == (4, 1), "Not a single LONG")
        start, size = tags[start_tag][2], tags[size_tag][2]
        require(size and start+size <= len(data), "Span outside file")
        spans.append((start, start+size))
        offset = u32(end)
    main, thumb, rgb, raw = spans
    require(offset == 0 and end+4 <= thumb[0] and thumb[1] <= main[0]
            and main[1] <= rgb[0] and rgb[1] <= raw[0], "Unexpected span order")
    require(jpeg_frame(data[slice(*main)])[0] == (0xc0,5184,3456,8,(33,17,17)), "Unexpected preview")
    require(jpeg_frame(data[slice(*thumb)])[0][:4] == (0xc0,160,120,8), "Unexpected thumbnail")
    raw_frame, _ = jpeg_frame(data[slice(*raw)])
    require(raw_frame[0] == 0xc3 and raw_frame[3] == 14, "Unexpected RAW stream")
    return spans, length_pos


def probe(original, jpeg):
    import numpy as np
    import rawpy
    import simplejpeg

    spans, field = parse(original)
    start, end = spans[0]
    room = end-start
    source_frame, scan = jpeg_frame(jpeg)
    require(source_frame == jpeg_frame(original[start:end])[0], "Input JPEG frame differs")
    print("LibRaw", rawpy.libraw_version, "rawpy", rawpy.__version__,
          "simplejpeg", simplejpeg.__version__, "numpy", np.__version__)
    print("input bytes", len(jpeg), "scan through last byte before EOI", len(jpeg)-scan-2)
    source = simplejpeg.decode_jpeg(jpeg)
    for quality in range(95, 34, -1):
        enc = simplejpeg.encode_jpeg(source, quality=quality, colorsubsampling='422', fastdct=False)
        # Match the Canon preview's lack of a JFIF application segment.
        require(enc[2:6] == b'\xff\xe0\x00\x10' and enc[6:11] == b'JFIF\0', "Unexpected JFIF header")
        candidate = enc[:2]+enc[20:]
        if len(candidate) <= room:
            break
        over = len(candidate)
    else:
        raise ValueError("No fitting quality in tested range")
    if quality < 95:
        print("next quality", quality+1, "bytes", over)
    require(jpeg_frame(candidate)[0] == source_frame, "Frame changed")
    print("selected quality", quality, "bytes", len(candidate), "padding", room-len(candidate))
    preview = simplejpeg.decode_jpeg(candidate)
    sse = 0
    for row in range(0, source.shape[0], 32):
        diff = source[row:row+32].astype(np.int32)-preview[row:row+32]
        sse += int((diff*diff).sum(dtype=np.int64))
    psnr = 10*math.log10(255**2*source.size/sse) if sse else math.inf
    print("decoded RGB PSNR vs enhanced JPEG", round(psnr, 2), "dB")

    shadow = bytearray(original)
    shadow[start:end] = candidate.ljust(room, b'\0')
    struct.pack_into('<I', shadow, field, len(candidate))
    require(len(shadow) == len(original) and shadow[:field] == original[:field]
            and shadow[field+4:start] == original[field+4:start] and shadow[end:] == original[end:],
            "Change outside preview and length")
    again, pos = parse(shadow)
    require(field == pos and again[0] == (start, start+len(candidate))
            and spans[1:] == again[1:], "Unexpected IFD relocation")

    def decode(blob, expected):
        # LibRaw can keep a pointer into the input through unpack/thumbnail.
        # Hold both the immutable input and its stream until the decoder closes.
        contents = bytes(blob)
        with io.BytesIO(contents) as stream, rawpy.imread(stream) as raw:
            # LibRaw may insert APP1 EXIF into its returned preview stream.
            # Compare decoded pixels instead of the JPEG wrapper's bytes.
            sensor = raw.raw_image
            digest = hashlib.sha256(memoryview(sensor).cast("B")).hexdigest()
            extracted = raw.extract_thumb()
            require(extracted.format == rawpy.ThumbFormat.JPEG
                    and np.array_equal(simplejpeg.decode_jpeg(extracted.data), expected),
                    "LibRaw preview mismatch")
            return sensor.shape, str(sensor.dtype), digest

    before = decode(original, simplejpeg.decode_jpeg(original[start:end]))
    after = decode(shadow, preview)
    require(before == after, "Different unpacked sensor values")
    print("PASS LibRaw unpacked mosaic", before[:2], "unchanged. Both previews match expected pixels.")
    print("PASS equal file length, all bytes outside IFD0 image and length unchanged. RAM only.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cr2", type=Path)
    cli.add_argument("--jpeg", type=Path, help="Enable the in-memory preview test on this paired JPEG")
    args = cli.parse_args()
    data = args.cr2.read_bytes()
    spans, _ = parse(data)
    print(args.cr2.name, len(data), "bytes")
    for idx, (a, b) in enumerate(spans):
        print(f"IFD{idx} offset {a}, length {b-a}, exclusive end {b}")
    if args.jpeg:
        require(args.jpeg.stem.upper() == args.cr2.stem.upper(), "Expected matching DCF stems")
        probe(data, args.jpeg.read_bytes())


if __name__ == "__main__":
    main()
