"""Analyze retained W22 descriptor changes. No inferred base is ever read."""
from pathlib import Path
import json
import observe

ROOT=Path(__file__).resolve().parents[3]
def analyze(probe):
    j=json.loads(probe.read_text(encoding="utf8"))
    geom=observe.summarize(probe.with_name("digic.json"))
    assert geom["header"]["seq"]==j["seq"]
    segments=sorted([r for r in geom["rows"] if r["pair"]==[28,22] and
        r["route"]=="encode-candidate" and r["rd_bytes"]==17915904 and
        r["flags"][0]=="0x20040000"],key=lambda row:row["begin"])
    first=segments[0]["begin"]
    # Count complete retained rows only. An aggregate crossing the
    # 110-tick bound cannot be separated into individual tick readings.
    rows=[r for r in segments if r["begin"]<=first+110]
    assert all(b["begin"]>a["end"] for a,b in zip(rows,rows[1:]))
    counts=[]
    for r in rows:
        in_window=min(r["end"],first+110)-r["begin"]+1
        lo=max(0,r["n"]-max(r["end"]-first-110,0))
        hi=min(r["n"],in_window)
        assert 0<=lo<=hi
        counts.append(dict(dt=r["begin"]-first,through=r["end"]-first,
                lo=lo,hi=hi,flag=r["flags"][1],capacity=r["wr_bytes"]))
    def bounds(flags):
        return [sum(x[k] for x in counts if x["flag"] in flags) for k in ("lo","hi")]
    a,b=bounds(["0x20000001"]),bounds(["0x20000001","0x20000003"])
    delta=j["tick"][1]-first if j["tick"][1] else None
    return dict(number=j["file"],rows=counts,first_mode=a,both_modes=b,
            actual_top_points=8*j["mask"][0].bit_count(),actual_bottom_points=8*j["mask"][1].bit_count(),
            lower_delta_ticks=delta,whole_trace=geom["complete"],predicted_pixels=None)

if __name__=="__main__":
    files=ROOT/"private/organization/s35a-tests"
    data=json.loads((files/"results.json").read_text(encoding="utf8"))
    report=[analyze(ROOT/"private/studio-link/samples"/r["source"]/"pixels.json") for r in data if "header" in r]
    for rec in report:
        print(rec["number"],rec["first_mode"],rec["both_modes"],"actual lower",rec["actual_bottom_points"],"points, delta",rec["lower_delta_ticks"])
    # This explains the gap, but says nothing about the unobserved memory.
    assert report[0]["number"]==3226 and report[0]["first_mode"]==[7,7]
    assert report[0]["actual_top_points"]==56 and report[0]["actual_bottom_points"]==0
    assert report[1]["number"]==3227 and report[1]["lower_delta_ticks"]==58
    (files/"segments.json").write_text(json.dumps(report,indent=2)+"\n")
