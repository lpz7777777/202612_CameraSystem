"""Independent S35 diagnostic. Never promote paired passes to a full frame.

Discovery 3222. Fixed prediction for the next probe: two identical R28
upper grids, signed UYVY in both, reduced image spanning the full field.
All comparisons use the IJG fixed point implementation from bridge/unpack.c.
"""
import json,sys
from pathlib import Path
import numpy as np
import compare

def ijg(words):
    u,y,v,_=compare.unpack(words).astype(np.int64).T
    u,v=(u+128)%256-128,(v+128)%256-128
    r=y+((91881*v+32768)>>16)
    g=y+((32768-22553*u-46802*v)>>16)
    b=y+((116130*u+32768)>>16)
    return np.clip(np.stack((r,g,b),axis=1),0,255)
def check(obj):
    v=compare.analyze(obj)
    if (obj["mask"]!=[255]*3 or obj["refmask"]!=[65535]*2 or obj["fail"] or
        obj["flags"]&31!=31 or not 0<obj["tick"][0]<obj["tick"][1]<obj["tick"][2]<=5000):
        return dict(valid=False,reason="partial grid, rejected sample or unordered time")
    w=np.array(obj["yuv"],dtype=np.int64)
    rgb=np.array(obj["ref"])
    same=int((w[:64]==w[64:128]).sum())
    tests=[]
    for a in (w[:64],w[64:128]):
        tests.append([compare.metrics(ijg(a),target) for target in np.split(rgb[0],2)])
    small=compare.metrics(ijg(w[128:]),rgb[1])
    informative=np.abs(rgb[0,:64]-rgb[0,64:]).mean()>20
    repeated=bool(same==64 and informative and tests[0][0]["mae"]<5 and tests[0][1]["mae"]>20)
    return dict(valid=True,equal_words=same,passes_to_top_bottom=tests,
                repeated_upper=repeated,half_layout_supported=v["raw"]["half_layout_supported"],
                reduced_fixed=small,reduced_supported=v["reduced"]["supported"],
                prediction_met=bool(repeated and small["mae"]<8 and v["reduced"]["supported"]),
                acceleration_qualified=False)
if __name__=="__main__":
    for file in sys.argv[1:]:
        path=Path(file)
        if path.name!="pixels.json":raise ValueError("expected pixels.json")
        obj=json.loads(path.read_text(encoding="utf-8-sig"))
        result=check(obj)
        path.with_name("repeat35.json").write_text(json.dumps(result,indent=2)+"\n")
        if not result["valid"]: print(obj["file"],result);continue
        print(obj["file"],"equal",result["equal_words"],"upper/lower MAE",
              [[x["mae"] for x in row] for row in result["passes_to_top_bottom"]],
              "reduced MAE",result["reduced_fixed"]["mae"],"prediction met",result["prediction_met"])
