"""S30.2 cold-boot update tests. WSL/Linux temporary directory only."""
import ctypes as ct
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

if os.name != "posix" or not __debug__:
    raise SystemExit("Use WSL without -O; B: must be a temporary relative directory")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
TREE = Path((Path.home() / "ml700d-work/s30b.path").read_text().strip())
SRC = TREE / "src"
sys.path.insert(0,str(ROOT / "studio-link"))
import link_client as client

NONE, LOADED, CHECKING, CHECKED, APPLYING, DONE, BAD, UNSAFE, RECOVER, ROLLED = range(10)
INBOX = Path("B:/ML/LINK/INBOX.PKG")
TARGETS = (1018,1001,1000)
OLD,NEW = ("s30","s30a") if "--legacy-pair" in sys.argv else ("s30a","s30b")
BEFORE = {i:(ROOT / ("build/700D.115-"+OLD) / client.MAP[i]).read_bytes() for i in TARGETS}
AFTER = {i:(ROOT / ("build/700D.115-"+NEW) / client.MAP[i]).read_bytes() for i in TARGETS}
PACKAGE = client.bundle(BEFORE,AFTER,TARGETS)
DIGEST = PACKAGE[-32:]
assert len(PACKAGE)>16384 and PACKAGE[-32:] == client.sha(PACKAGE[:-32])


def compile_host(tmp):
    # Keep the production menu and worker (normally skipped by the old host).
    fixture = (ROOT / "firmware/link/tests/host.c").read_text()
    assert fixture.count("#define SL_TEST_HOST 1") == 1
    fixture = fixture.replace("#define SL_TEST_HOST 1", "")
    fixture = fixture.replace("#define FIO_RemoveFile unlink",
                              "static int block_io;\n#define FIO_RemoveFile(p) (block_io==8?-1:unlink(p))")
    fixture = fixture.replace("#define FIO_CreateDirectory(p) mkdir(p,0700)",
                              "#define FIO_CreateDirectory(p) (block_io==6?-1:mkdir(p,0700))")
    fixture = fixture.replace('#include "studio_update.inc"',
                              '#include "menu.h"\n#include "studio_update.inc"')
    fixture += '\n#include "hooks.c"\n'
    (tmp / "fixture.c").write_text(fixture)
    source = SRC / "studio_update.inc"
    print("studio_update.inc",hashlib.sha256(source.read_bytes()).hexdigest(),flush=True)
    print("release pair",OLD,NEW,"bytes",len(PACKAGE),"package SHA256",hashlib.sha256(PACKAGE).hexdigest(),flush=True)
    subprocess.run(["gcc","-std=c11","-O2","-shared","-fPIC","-D_GNU_SOURCE","-Wall","-Werror",
                    "-Wno-unused-function","-Wno-int-to-pointer-cast",
                    "-fsanitize=undefined","-fno-sanitize-recover=all",
                    "-I",HERE,"-I",SRC,tmp/"fixture.c",SRC/"sl_digest.c","-o",tmp/"update.so"],
                   env={**os.environ,"TMPDIR":str(tmp)},check=True)
    updater = ct.CDLL(str(tmp/"update.so"))
    updater.chunk.argtypes = [ct.c_uint]*4 + [ct.c_void_p]
    updater.label.restype = ct.c_char_p
    return updater


def verify_files(files):
    for key,data in files.items():
        assert (Path("B:") / client.MAP[key]).read_bytes() == data, key


def write_files(files):
    for key,data in files.items():
        dst = Path("B:") / client.MAP[key]
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_bytes(data)


def counts(n=0):
    assert lib.received()==lib.total_bytes()==n,(lib.received(),lib.total_bytes(),n)


def cycle():
    lib.power_cycle()
    lib.failures(0,0,0)
    lib.lock(0)
    counts()
    assert not lib.finished() and lib.state_value()==NONE


def enter(action, before=0):
    lib.begin_set(1)
    assert lib.queued_action()==action
    assert lib.state_value()==(APPLYING if action else CHECKING)
    counts(before)


def finish(state,n=0):
    lib.finish_set()
    assert lib.queued_action()==-1 and lib.state_value()==state,(lib.state_value(),state)
    counts(n)


def checked():
    enter(0)
    finish(CHECKED,len(PACKAGE))
    assert lib.label().decode().lower()==DIGEST[:6].hex()
    assert lib.file_moves()==0 and not lib.finished()
    verify_files(BEFORE)


def test():
    write_files(BEFORE)
    cycle()
    assert lib.label()==b"SET: Check"
    lib.begin_set(0)
    assert lib.queued_action()==-1
    enter(0);finish(NONE)
    assert lib.label()==b"No package" and not INBOX.exists()
    assert lib.attempt(1,0)==BAD
    lib.missing_card(1)
    assert not lib.chunk(5,0,0,0,b"") and lib.io_reason()==1
    lib.missing_card(0)
    for reason,io in [(1,2),(2,5),(3,4)]:
        lib.lock(reason)
        assert not lib.chunk(5,0,0,0,b"") and lib.io_reason()==io
    lib.lock(0)
    lib.fail_io(6)
    assert not lib.chunk(5,0,0,0,b"") and lib.io_reason()==6 and not INBOX.parent.exists()
    lib.fail_io(0)
    for pos in range(0,len(PACKAGE),16384):
        data = PACKAGE[pos:pos+16384]
        assert lib.chunk(4,len(PACKAGE),pos,len(data),data)
        if not pos:
            lib.begin_set(1)
            assert lib.queued_action()==-1
    assert INBOX.read_bytes()==PACKAGE
    counts(len(PACKAGE))
    assert lib.state_value()==LOADED and lib.io_reason()==0
    cycle()
    lib.fail_io(8)
    assert not lib.chunk(5,0,0,0,b"") and lib.io_reason()==8 and INBOX.read_bytes()==PACKAGE
    lib.fail_io(0)
    assert lib.attempt(1,0)==BAD and not lib.file_moves()
    counts()
    assert lib.attempt(0,0)==CHECKED
    counts(len(PACKAGE))
    verify_files(BEFORE)
    cycle()
    print("PASS absent package, non-physical event, unfinished live upload, lost counters, direct apply denied")

    for end in (0,15,123,124,16384,len(PACKAGE)-1):
        INBOX.write_bytes(PACKAGE[:end])
        cycle();enter(0);finish(BAD)
        assert INBOX.read_bytes()==PACKAGE[:end] and not lib.file_moves()
    with INBOX.open("wb") as f:
        f.truncate(4*1024*1024+1)
    cycle();enter(0);finish(BAD)
    assert not lib.chunk(5,0,0,0,b"") and lib.io_reason()==7 and INBOX.exists()
    for pos in (0,16,len(PACKAGE)//2,len(PACKAGE)-1):
        broken = bytearray(PACKAGE)
        broken[pos] ^= 1
        INBOX.write_bytes(broken)
        cycle();enter(0);finish(BAD)
        assert INBOX.read_bytes()==broken and not lib.file_moves()
    wrong_model = bytearray(PACKAGE[:-32])
    struct.pack_into("<I",wrong_model,4,0)
    INBOX.write_bytes(wrong_model+client.sha(wrong_model))
    cycle();enter(0);finish(BAD)
    verify_files(BEFORE)
    print("PASS zero-length, 5 torn lengths, oversize, 4 corruptions and wrong camera model")

    INBOX.write_bytes(PACKAGE)
    for key in TARGETS:
        old = BEFORE[key]
        for changed in (old[:-1],bytes([old[0]^1])+old[1:]):
            write_files({key:changed})
            cycle();enter(0);finish(BAD)
            assert not lib.file_moves() and lib.attempt(1,0)==BAD
            verify_files({**BEFORE,key:changed})
            counts()
        write_files({key:old})
    for reason in (1,2,3):
        cycle();lib.lock(reason);lib.begin_set(1)
        assert lib.state_value()==UNSAFE and lib.queued_action()==-1
        counts()
    for failure in [(1,0,0),(0,1,0)]:
        cycle();lib.failures(*failure);lib.begin_set(1)
        if lib.queued_action()==0:
            lib.finish_set()
        assert lib.state_value()==UNSAFE and not lib.file_moves()
        counts()
    ticket=Path("B:/ML/FILM/Q0000064.PND")
    ticket.write_bytes(b"pending")
    cycle();enter(0);finish(UNSAFE);ticket.unlink()
    verify_files(BEFORE)
    print("PASS old-file length/content mismatch on 3 targets, busy, battery, review, worker/OOM denial, pending ticket")

    cycle();checked()
    alternative = AFTER.copy()
    original = AFTER[1018]
    alternative[1018]=bytes([original[0]^1])+original[1:]
    replacement=client.bundle(BEFORE,alternative,TARGETS)
    assert replacement!=PACKAGE and len(replacement)==len(PACKAGE)
    INBOX.write_bytes(replacement)
    enter(1,len(PACKAGE));finish(BAD,len(PACKAGE))
    verify_files(BEFORE)
    assert not lib.file_moves()
    INBOX.write_bytes(PACKAGE)
    cycle();checked()
    write_files({1018:BEFORE[1018][::-1]})
    enter(1,len(PACKAGE));finish(BAD,len(PACKAGE))
    assert lib.file_moves()==0
    write_files(BEFORE)
    cycle();checked();lib.advance(30000)
    assert lib.label()==b"Check again"
    enter(0,len(PACKAGE));finish(CHECKED,len(PACKAGE))
    assert not lib.file_moves()
    cycle();checked();cycle();checked()
    print("PASS package substitution, 30 s confirmation timeout and restart between two SET events")

    for failure in range(1,7):
        cycle();checked();lib.failures(0,0,failure)
        enter(1,len(PACKAGE));finish(ROLLED,len(PACKAGE))
        verify_files(BEFORE)
    cycle();checked()
    enter(1,len(PACKAGE));finish(DONE,len(PACKAGE))
    assert lib.label()==b"Restart" and lib.finished() and lib.file_moves()==6
    assert not lib.chunk(5,0,0,0,b"") and lib.io_reason()==3
    verify_files(AFTER)
    assert INBOX.read_bytes()==PACKAGE
    for key in TARGETS:
        old, = INBOX.parent.glob(f"U*/O{key:04d}.BIN")
        assert old.read_bytes()==BEFORE[key]
    lib.begin_set(1);assert lib.queued_action()==-1
    cycle();enter(0);finish(BAD)
    verify_files(AFTER)
    print("PASS 6 rename failures rolled back, two simulated SET events, 3 exact backups and post-update repeat rejection")
    print("PASS io codes 0 through 8, stale inbox preserved when cleanup blocked")
    print("PASS simulated cold package bytes",len(PACKAGE),"UBSan, local throwaway directory only")


if __name__=="__main__":
    cwd = Path.cwd()
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        tmp = Path(folder)
        lib = compile_host(tmp)
        try:
            os.chdir(tmp)
            assert INBOX.resolve().is_relative_to(tmp)
            test()
        finally:
            os.chdir(cwd)
