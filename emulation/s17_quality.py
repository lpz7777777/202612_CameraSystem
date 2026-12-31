#!/usr/bin/env python3
"""Compare the 720x480 guest output with the original JPEG and IFD1.

Windows Python with Pillow and numpy. Pass the directory printed by
s17_yuv.py, for example python -B emulation/s17_quality.py private/emulation/s17-yuv-xxxxx
No rendered image is written. An ideal host reconstruction and the degraded
alternative are computed only in RAM for comparison with each guest dump.
"""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SIZE = 720, 480
FRAMES = ("warm", "preloaded", "selected", "two", "four", "pixel", "panned", "fit", "scrub")


def planes(im):
    # Same LCD conversion as the 700D, with two luma samples and signed
    # shared chroma for each horizontal pair. Report Y, U and V separately.
    r, g, b = np.asarray(im, dtype=np.int32).transpose(2, 0, 1)
    y = (218*r + 732*g + 74*b + 512) >> 10
    r, g, b = (c[:, ::2]+c[:, 1::2] for c in (r, g, b))
    u = (-117*r - 395*g + 512*b + 1024) >> 11
    v = (512*r - 465*g - 47*b + 1024) >> 11
    return y, np.clip(u, -128, 127), np.clip(v, -128, 127)


def reference(jpeg, level, dx, dy):
    with Image.open(jpeg) as photo:
        assert photo.size == (5184, 3456) and photo.mode == "RGB"
        width, height = photo.size
        w, h = (width >> level, height >> level) if level < 3 else SIZE
        x = (width-w)//2+dx
        y = (height-h)//2+dy
        assert x >= 0 and y >= 0 and x+w <= width and y+h <= height
        box = x, y, x+w, y+h
        if (w, h) == SIZE:
            # No resize, including for the panned crop.
            full = planes(photo.crop(box))
        else:
            full = planes(photo.resize(SIZE, Image.Resampling.LANCZOS, box))
        exif = photo.info["exif"]
        soi = exif.index(b"\xff\xd8\xff")
        with Image.open(BytesIO(exif[soi:])) as tile:
            assert tile.size == (160, 120)
            # Boundaries of the active area of the letterboxed camera IFD1.
            crop = x*160/width, 7+y*106/height, (x+w)*160/width, 7+(y+h)*106/height
            thumb = planes(tile.convert("RGB").resize(SIZE, Image.Resampling.BICUBIC, crop))[0]
    return full, thumb, box


def assess(out):
    records = json.loads((ROOT/"private/organization/s17-photo-backup.json").read_text(encoding="utf-8-sig"))
    photos = {Path(r["Path"].replace("\\", "/")).name: r for r in records if r["Path"].endswith(".JPG")}
    states = json.loads((out/"state.json").read_text())
    table = {}
    for label in FRAMES:
        s = states[label]
        level = s["pv_zoom"]
        assert s["pv_quality"] == 2 and s["pv_delivered"] == s["pv_ticket"]+1
        assert s["pv_tiles"] in (0, 9) and not s["pview_bmp"]
        info = photos[s["file"]]
        jpeg = ROOT/info["Backup"].replace("\\", "/")
        assert hashlib.sha256(jpeg.read_bytes()).hexdigest().upper() == info["SHA256"]
        (ref, ref_u, ref_v), tiny, box = reference(jpeg, level, s["pv_dx"], s["pv_dy"])
        data = (out/(label+".uyvy")).read_bytes()
        assert len(data) == SIZE[0]*SIZE[1]*2
        actual = np.frombuffer(data, dtype=np.uint8)[1::2].reshape(SIZE[::-1])
        chroma = np.frombuffer(data, dtype=np.int8)[::2].reshape(SIZE[::-1])
        u_mae = float(np.abs(chroma[:, ::2]-ref_u).mean())
        v_mae = float(np.abs(chroma[:, 1::2]-ref_v).mean())
        delta = np.abs(actual-ref)
        mae = float(delta.mean())
        thumb = float(np.abs(tiny-ref).mean())
        p95 = float(np.percentile(delta, 95))
        table[label] = {
            "file": s["file"], "source_box": list(box), "guest_mae": round(mae, 4),
            "guest_p95": round(p95, 4), "thumbnail_mae": round(thumb, 4),
            "u_mae": round(u_mae, 4), "v_mae": round(v_mae, 4),
            "guest_sha256": hashlib.sha256(data).hexdigest(),
        }
        print(f"{label:10} {s['file']} {str(box):27} MAE Y={mae:6.3f} p95={p95:4.0f} "
              f"U={u_mae:.3f} V={v_mae:.3f} thumbnail MAE={thumb:6.3f}")
    (out/"quality.json").write_text(json.dumps(table, indent=2))
    for label, stats in table.items():
        assert stats["guest_mae"] < stats["thumbnail_mae"], f"{label} no better than IFD1"
        assert stats["guest_mae"] < (3 if label in ("pixel","panned") else 10), f"{label} poor fit"
        assert max(stats["u_mae"], stats["v_mae"]) < 8, f"{label} chroma mismatch"
    assert table["fit"]["guest_sha256"] == table["selected"]["guest_sha256"]
    print("PASS guest JPEG versus original luminance, 720x480, native-size detail and exact return to fit")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    assess(parser.parse_args().folder)
