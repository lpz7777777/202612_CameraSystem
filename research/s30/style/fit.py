"""Measure reduced color models against S30 LUTs. No camera or style file I/O."""
import csv
import json
import os
from pathlib import Path
import sys

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FILM = ROOT / "build/700D.115-s30/ML/FILM"
MODEL = ["affine", "curve_matrix", "curve_six", "curve_six_smooth"]


def features(rgb, mono):
    # Display RGB. Use the original lab's separate mono luminance convention.
    y = rgb @ ([.30, .60, .10] if mono else [.2126, .7152, .0722])
    knots = np.maximum(0, 1 - abs(y[:, None] * 16 - np.arange(17)))
    uv = rgb[:, [0, 2]] - y[:, None]
    # Barycentric hue basis in R,G,B,C,M,Y order. The entries sum to chroma.
    mid = np.sort(rgb, axis=1)[:, 1:2]
    six = np.maximum(0, np.c_[rgb - mid, mid - rgb])
    c = six.sum(axis=1, keepdims=True)
    h = six / np.maximum(c, 1e-12)
    smooth = c**.75 * h**2 * (3 - 2*h)
    return [np.c_[rgb, np.ones(len(rgb))], np.c_[knots, uv],
            np.c_[knots, six], np.c_[knots, uv, smooth]]


def fit(x, target):
    # Exact clipping masks the unknown pre-clipping value. Fit the interior.
    coef = []
    for t in target.T:
        good = (t > 0) & (t < 1)
        a, _, rank, _ = np.linalg.lstsq(x[good], t[good], rcond=None)
        assert rank == x.shape[1]
        coef.append(a)
    return np.array(coef).T


def fixed(rgb, coeff, mono):
    """Integer prototype using 1572 bytes of tables and two hue weights per pixel."""
    level = np.arange(256) / 255
    curve = np.maximum(0, 1 - abs(level[:, None] * 16 - np.arange(17))) @ coeff[:17]
    table = np.rint(np.vstack([curve, coeff[17:]]) * 16384).astype(np.int32)
    assert table.shape == (262, 3) and abs(table).max() < 32768
    u = np.rint(rgb * 255).astype(np.int32)
    assert np.allclose(u / 255, rgb)
    weights = np.array([4915, 9830, 1639] if mono else [3483, 11718, 1183], np.int32)
    assert weights.sum() == 16384
    y = (u @ weights + 8192) >> 14
    lo, mid, hi = np.sort(u, axis=1).T
    value = table[y] * 255
    value += table[256 + u.argmax(axis=1)] * (hi - mid)[:, None]
    value += table[259 + u.argmin(axis=1)] * (mid - lo)[:, None]
    return np.clip((value + 8192) >> 14, 0, 255) / 255


def tetra(lut, rgb):
    coords = rgb * 32
    base = np.minimum(31, coords.astype(int))
    frac = coords - base
    order = np.argsort(-frac, axis=1)
    f = np.take_along_axis(frac, order, axis=1)
    weights = -np.diff(f, prepend=1., append=0., axis=1)
    steps = np.array([1, 33, 1089])
    indices = (base @ steps)[:, None] + np.c_[np.zeros(len(rgb), int), steps[order].cumsum(axis=1)]
    return (lut[indices] * weights[:, :, None]).sum(axis=1)


def samples():
    from PIL import Image
    frames = json.loads((ROOT / "firmware/s30/accel/field.json").read_text())["results"]
    out, assigned = [], []
    for f in frames:
        path = ROOT / "private/organization" / (f["source"] + "-field/card/ML/FILM/BACKUP")
        with Image.open(path / f"100CANON/IMG_{f['frame']}.JPG") as im:
            assert im.mode == "RGB" and im.size == (5184, 3456)
            # 108 x 72 samples from full-resolution pixels, no resizing.
            out.append(np.asarray(im)[24::48, 24::48].reshape(-1, 3).copy())
        assigned.extend([f["film"]] * len(out[-1]))
    return np.concatenate(out) / 255, np.array(assigned)


def measure(rows, film, domain, model, target, pred):
    errors = abs(target - pred.clip(0, 1)) * 255
    worst = errors.max(axis=1)
    stats = [errors.mean(), np.percentile(worst, 95), worst.max(), 100 * (worst > 4).mean()]
    rows.append([film, domain, model, len(errors), *[round(float(v), 4) for v in stats]])


def main():
    book = json.loads((FILM / "ORIGINAL/FILM.JSN").read_text(encoding="utf8"))
    assert (book["space"], book["edge"], book["order"]) == ("sRGB", 33, "red-fastest")
    assert len(book["films"]) == 10
    grid = np.indices((33, 33, 33)).reshape(3, -1)[::-1].T
    train = (grid % 2 == 0).all(axis=1)
    rgb = grid / 32
    assert train.sum() == 4913 and (~train).sum() == 31024
    photo, assigned = (None, None) if "--grid-only" in sys.argv else samples()
    weights, rows = {}, []
    for item in book["films"]:
        key, name = item["id"], item["name"]
        raw = (FILM / item["binary"]).read_bytes()
        assert raw[:8] == b"S11F\x01\x40\x21" + bytes([key])
        lut = np.frombuffer(raw, dtype="<u2", offset=64).reshape(-1, 3) / 65535
        original = np.loadtxt(FILM / "ORIGINAL" / item["archive"], skiprows=6)
        assert lut.shape == rgb.shape and np.max(abs(lut - original)) < .51 / 65535
        np.testing.assert_allclose(tetra(lut, rgb), lut, atol=1e-12)
        mono = item["recipe"].get("mono", False)
        weights[name] = {}
        grid_models = features(rgb, mono)
        if photo is not None:
            field = tetra(lut, photo)
            photo_models = features(photo, mono)
        for ix, model in enumerate(MODEL):
            x = grid_models[ix]
            coeff = fit(x[train], lut[train])
            weights[name][model] = coeff.round(9).tolist()
            measure(rows, name, "blind", model, lut[~train], x[~train] @ coeff)
            if photo is not None:
                p = photo_models[ix] @ coeff
                measure(rows, name, "pooled", model, field, p)
                match = assigned == key
                if match.any():
                    measure(rows, name, "matched", model, field[match], p[match])
                if model == "curve_six":
                    qi = fixed(photo, coeff, mono)
                    measure(rows, name, "pooled", "fixed6", field, qi)
                    if match.any():
                        measure(rows, name, "matched", "fixed6", field[match], qi[match])
    for domain in ("blind", "pooled", "matched"):
        for model in MODEL + ["fixed6"]:
            subset = [r for r in rows if r[1:3] == [domain, model]]
            if subset:
                print(domain, model, "mean per-film MAE, P95(max abs), max, %>4",
                      np.mean([r[4:] for r in subset], axis=0).round(3))
    filename = "grid.csv" if photo is None else "metrics.csv"
    with (HERE / filename).open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(["stock", "test", "model", "n", "mae8", "p95max8", "max8", "pct_max_gt4"])
        writer.writerows(rows)
    (HERE / "coefficients.json").write_text(json.dumps(weights, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
