"""Generate only missing Studio characters, using Fusion Pixel 12px SC (OFL)."""
import hashlib
import io
import tarfile
from fontTools.ttLib import TTFont
from PIL import ImageFont
import sys
from pack_language import ROOT, HEADER, GLYPH, read_labels, extra_labels
mode = next((name for name in ("s28","s27","s26","s25","s24","s20","s19","s18","s17","s16","s15","s14","s13","s12","s11","s10","s8","s6","s5","s4","s3") if "--"+name in sys.argv),"studio")

archive = ROOT.parent / "vendor/fusion-pixel-sc-5.3.1.tgz"
if hashlib.sha256(archive.read_bytes()).hexdigest() != "89bd231e96ab983ee2c5a0c88e622a9b283e96fd5ec9da65ee7928b4f23b6def":
    raise ValueError("Unexpected font archive")
with tarfile.open(archive) as f:
    tt = TTFont(f.extractfile("package/files/fusion-pixel-12px-proportional-sc-latin-400-normal.woff"))
    tt.flavor = None
    buf = io.BytesIO()
    tt.save(buf)
    buf.seek(0)
    font = ImageFont.truetype(buf, 12)
original = (ROOT / "assets/zh_cn.bin").read_bytes()
_, _, _, _, count, _, pos = HEADER.unpack_from(original)
known = {r[0] for r in GLYPH.iter_unpack(original[pos:pos+GLYPH.size*count])}
chars = {ord(ch) for p in extra_labels(mode)
         for text in read_labels(p).values() for ch in text if ord(ch) >= 128} - known
result = bytearray()
for cp in sorted(chars):
    if cp not in tt.getBestCmap():
        raise ValueError(f"No glyph U+{cp:04X}")
    mask, (x, y) = font.getmask2(chr(cp), mode="1", anchor="ls")
    w, h = mask.size
    rows = [0]*16
    for j in range(h):
        for i in range(w):
            if mask[j*w+i]:
                assert 0 <= 13+y+j < 16 and 0 <= i+x < 12
                rows[13+y+j] |= 1 << (11-i-x)
    advance = round(font.getlength(chr(cp)))
    assert any(rows) and 0 < advance <= 12
    result.extend(GLYPH.pack(cp, advance, *rows))
(ROOT / mode / "extra.glyphs").write_bytes(result)
print(f"Added {len(chars)} glyphs")
