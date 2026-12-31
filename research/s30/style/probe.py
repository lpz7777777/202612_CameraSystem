"""Offline ARMv5 test. Stream the samples between NumPy and Unicorn in memory."""
from pathlib import Path
from struct import pack
from struct import unpack
from itertools import permutations
from hashlib import sha256
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FILM = ROOT / "build/700D.115-s30/ML/FILM"


def prepare():
    import fit
    from fit import np
    out = sys.stdout.buffer
    coeff = json.loads((HERE / "coefficients.json").read_text())
    rgb, assigned = fit.samples()
    assert sorted(set(assigned)) == [1, 6, 9]
    for key in (1, 6, 9):
        item = json.loads((FILM / "ORIGINAL/FILM.JSN").read_text(encoding="utf8"))["films"][key-1]
        a = np.array(coeff[item["name"]]["curve_six"])
        knots = np.maximum(0, 1 - abs(np.arange(256)[:, None]/255 * 16 - np.arange(17)))
        table = np.rint(np.vstack([knots @ a[:17], a[17:]]) * 16384).astype("<i2")
        x = rgb[assigned == key]
        px = np.rint(np.c_[x, np.zeros(len(x))] * 255).astype("u1")
        expect = np.rint(fit.fixed(x, a, False) * 255).astype("u1")
        lut = np.fromfile(FILM / item["binary"], dtype="<u2", offset=64).reshape(-1, 3)
        ideal = np.rint(fit.tetra(lut / 65535, x) * 255).astype("u1")
        out.write(pack("<I", len(px)))
        for data in (table, px, expect, ideal):
            out.write(data.tobytes())


def compare(a, b):
    diff = [abs(i-j) for i,j in zip(a,b,strict=True)]
    return dict(mae=round(sum(diff)/len(diff),5), peak=max(diff),
                pct_gt_2=round(100*sum(d>2 for d in diff)/len(diff),5))


def expand(t):
    q = list(zip(*[iter(unpack("<786h",t))]*3))
    curve = b"".join(pack("<4i",*(v*255 for v in row),0) for row in q[:256])
    slots = [bytes(32)] * 8
    for hi,mid,lo in permutations(range(3)):
        priority = [0]*3
        priority[hi],priority[mid] = 2,1
        r,g,b = priority
        slot = (r>g) + 2*(r>b) + 4*(g>b)
        row = []
        for k in range(3):
            a,b = q[256+hi][k],q[259+lo][k]
            m = [0]*3
            m[hi],m[mid],m[lo] = a,b-a,-b
            assert max(abs(z) for z in m)<32768
            row.extend([*m,0])
        slots[slot] = pack("<12h8x",*row)
    assert all(abs(z)<32768 for z in unpack("<786h",t))
    return curve + b"".join(slots) + bytes(1024) + bytes(range(256)) + b"\xff"*768


def measure():
    import unicorn
    sys.path[:0] = [str(ROOT / "firmware/s11/jpeg/tests"),str(ROOT / "firmware/s28/color")]
    from arm import Arm
    from pages import pages
    from elftools.elf.elffile import ELFFile
    src, dst, detail, small = 0x190000, 0x191000, 0x192000, 0x193000
    work, asset = 0x80000, 0x194000
    with Path(sys.argv[1]).open("rb") as binary:
        code = ELFFile(binary).get_section_by_name(".text").data()
    report = dict(release=sha256((FILM / "JSTREAM.MO").read_bytes()).hexdigest(),
                  text_sha256=sha256(code).hexdigest(),
                  unicorn=unicorn.__version__, tile=128, cases=[])
    assert report["release"] == "76bc56916e820b71f01698a9d98058c6b879ed299f91e41f471fbfd9c6bf4aff"
    count = 0
    def block(m,addr,size,data):
        nonlocal count
        count += size // 4
    def take(n):
        buf = sys.stdin.buffer.read(n)
        assert len(buf) == n
        return buf
    for key in [1, 6, 9]:
        n = int.from_bytes(take(4),"little")
        t, x, ref, ideal = take(1572), take(n*4), take(n*3), take(n*3)
        a = Arm(sys.argv[1])
        m = a.uc
        m.mem_map(0x400000, 0x100000)
        stock = (FILM / f"{key:02d}.BIN").read_bytes()
        desc, guards = pages(m, stock, [11,11,11], 0x400000)
        m.mem_write(asset, desc)
        size = a.call("film_workspace",5184,3456)
        assert 0<size<0x100000
        assert a.call("film_init",work,size,asset,len(desc)|0x80000000,key,5184,3456) == 1
        m.mem_write(small,t)
        m.mem_write(0x196000,expand(t))
        m.mem_write(detail,pack("<i",128)*128)
        m.hook_add(unicorn.UC_HOOK_BLOCK,block,begin=0x10000,end=0x7ffff)
        case = dict(stock=key,pixels=n)
        outputs = []
        for func in ["sf_tint","fixed6","fast6"]:
            out = bytearray()
            count = 0
            for pos in range(0,n,128):
                length = min(128,n-pos)
                m.mem_write(src, x[4*pos:4*(pos+length)])
                m.mem_write(dst, b"\xfd"*(length*3+16))
                if func == "sf_tint":
                    a.call(func,work,src,dst,detail,0,length)
                else:
                    a.call(func,small if func=="fixed6" else 0x196000,src,dst,detail,length)
                assert m.mem_read(dst+length*3,16) == b"\xfd"*16
                out.extend(m.mem_read(dst,length*3))
            outputs.append(out)
            case[func] = dict(slots=count,per_pixel=round(count/n,4),vs_tetra8=compare(out,ideal))
        assert outputs[1] == outputs[2] == ref
        assert all(m.mem_read(addr,len(page)) == page for addr,page in guards)
        case["vs_release8"] = compare(*outputs[:2])
        report["cases"].append(case)
        print(case,flush=True)
    assert not sys.stdin.buffer.read(1)
    assert sum(c["pixels"] for c in report["cases"]) == 209952
    (HERE / "arm.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    prepare() if sys.argv[1]=="prepare" else measure()
