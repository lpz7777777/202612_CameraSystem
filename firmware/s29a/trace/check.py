"""Run S29.1 worker simulation, parser and format checks. Requires GCC on Linux."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[2]
sys.path.insert(0, str(root / "tools"))
import s29a_trace as trace


def run(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True)


def routing_checks():
    geometry=[0,(31<<16)|10368,0]*4
    for second,rd,wr,index in ((False,2,4,7),(True,32,64,5)):
        for meaning,input_id,output_id in (("decode",5,3),("encode",3,5),("copy",6,6)):
            route=[index if c==input_id else 0 for c in (3,5,6)]
            def route_row(state):
                return (1,0,state,route[0],route[1],output_id,route[2],output_id,*geometry)
            for direction,bits in (("read",rd),("write",wr),("both",rd|wr)):
                d=trace.direction(route_row(1|bits),second)
                assert d["kind"]==direction+"-"+meaning
                assert d["rd_config_bytes"]==(331776 if bits&rd else None)
                assert d["wr_config_bytes"]==(331776 if bits&wr else None)
            for bits in (0,1,1|rd|wr|8,1|rd|wr|16):
                assert trace.direction(route_row(bits),second) is None
            route[:]=[index,index,0]
            assert trace.direction(route_row(1|rd|wr),second)["kind"]=="ambiguous"
    print("PASS R25/W18 and R13/W20 both directions, negative copy control, ambiguity and instability")


def decode_and_check(tmp):
    tests = {f.stem:trace.decode(f.read_bytes()) for f in tmp.glob("*.bin")}
    assert len(tests)==10
    for t in tests.values():
        assert t["memory"][0]["ml_bytes"]==0
        assert t["memory"][1]["ml_bytes"]==68800
        assert t["memory"][-1]["active_flags"]==["allowed_to_save"]
        if t["extra"]["mem_missed"]:
            assert t["allocation"] is None and t["extra"]["mem_missed"]==2
            continue
        assert t["allocation"]["delta_ml_bytes"]==0
        assert t["allocation"]["alloc"]==t["allocation"]["free"]
        assert 0<t["allocation"]["alloc"]<=61
        assert t["extra"]["save_wait_ms"]>=1000
        assert t["header"]["version"]==3
    assert tests["quick"]["memory"][-1]["view"]==1<<25
    assert tests["idle"]["header"]["on"]==0
    assert tests["delay"]["extra"]["wait_ms"]>34000
    assert 4900<tests["delay"]["header"]["span"]<5300
    assert tests["edit"]["extra"]["job_busy"]>0
    assert tests["edit"]["allocation"]["photo_alloc"]>0
    assert tests["edit"]["header"]["period"]==10000
    assert tests["edit"]["extra"]["trigger"]==22
    assert tests["touch"]["extra"]["trigger"]==255
    assert tests["touch"]["extra"]["evidence"]&128
    assert tests["long"]["header"]["span"]==30000
    assert tests["long"]["extra"]["save_wait_ms"]>9000
    assert tests["marks"]["header"]["missed"]>0
    assert tests["full"]["header"]["n"]==768
    assert tests["full"]["header"]["reason"]==3
    assert tests["trash"]["counts"]["R25/W18 both-decode"]>0
    print("PASS 10 v3 traces, delayed actual trigger, mode-only, memory/counter wrap, readback, saturation")
    def reject(buf):
        try:
            trace.decode(buf)
        except ValueError:
            return
        raise AssertionError("malformed trace accepted")
    data=(tmp/"delay.bin").read_bytes()
    for stop in (0,1,127,128,191,192,2240,7360,len(data)-1):
        reject(data[:stop])
    reject(data+b"x")
    for i in range(0,len(data),73):
        b=bytearray(data)
        b[i]^=1
        reject(b)
    for i,v in ((0,0),(4,4),(8,100000),(12,0),(16,10000),(24,0),(32,8),(36,0),
                (64,769),(68,129),(128,90000),(132,22),(136,0),(140,90000),
                (144,81),(160,79),(164,768),(172,1),(176,2),(180,1<<25),
                (192,10),(196,40000),(204,1<<24),(2240,1),(2252,5),(2300,512),
                (7360,8),(7368,128)):
        b=bytearray(data)
        struct.pack_into("<I",b,i,v)
        struct.pack_into("<I",b,124,trace.digest(b))
        if i==24: # the start counter may legitimately wrap to zero
            assert trace.decode(b)["header"]["start"]==0
        else:
            reject(b)
    print("PASS v3 bounds, digest, fresh-checksum malformed fields, time and resource order")
    import os
    gbk=dict(os.environ,PYTHONIOENCODING="gbk:strict")
    out=subprocess.check_output([sys.executable,"-B",root/"tools/s29a_trace.py",tmp/"delay.bin"],env=gbk)
    assert "微秒" in out.decode("gbk")
    print("PASS CLI piped output using GBK")
    legacy=root/"private/organization/s29-field/card/ML/LOGS"
    if legacy.is_dir():
        old=[trace.decode(f.read_bytes()) for f in trace.inputs(legacy)]
        assert old and all(t["header"]["version"]==2 and not t["memory"] for t in old)
        assert any("可能错过" in w for t in old for w in t["diagnostics"])
        print("PASS JP29 v2 read compatibility and missed-window diagnostic")


def main():
    routing_checks()
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        module=here.parent/"jpwatch"
        src=(module/"jpwatch.c").read_text(encoding="utf-8")
        worker=src[src.index('#include "record.h"'):src.index("static MENU_SELECT_FUNC")]
        (tmp/"worker.inc").write_text(worker,encoding="utf-8")
        run("gcc","-std=gnu11","-O2","-Wall","-Werror","-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast","-no-pie","-fsanitize=address,undefined",
            "-fno-sanitize-recover=all","-I",tmp,"-I",module,here/"test_worker.c",
            "-o","worker",cwd=tmp)
        run("./worker",cwd=tmp)
        decode_and_check(tmp)


if __name__=="__main__":
    main()
