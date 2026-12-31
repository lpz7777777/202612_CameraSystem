"""Prune disposable build and emulator work directories on the WSL host.

Keep every live path marker, installed tool, and upstream source tree. Retain
small top-level experimental scripts and logs in the cleanup report archive.
The apply mode is limited to the two known per-project WSL directories.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile


PROJECT = Path(__file__).resolve().parents[1]
WORK = Path.home() / "ml700d-work"
QEMU = Path.home() / "ml700d-qemu"
TEMP_TREE = re.compile(r"[a-zA-Z0-9_-]+\.[a-zA-Z0-9]{6,10}$")
QEMU_TEMP = re.compile(r"(?:dash|dash3|dashboard6|hosttest|sdl-check|shelf)\.[A-Za-z0-9]{6,10}$|s6-dashboard-frames-[A-Za-z0-9_]{8}$")


def markers():
    refs = set()
    for marker in [*WORK.glob("*.path"), *WORK.glob("*.dir")]:
        if marker.is_file():
            text = marker.read_text().strip()
            if text.startswith(str(WORK) + "/"):
                refs.add(Path(text).resolve())
    return refs


def references(names):
    # Check durable source and documentation for literal paths before pruning.
    roots = [PROJECT / x for x in ("tools", "firmware", "emulation", "research", "docs", "studio-link")]
    hits = set()
    matcher = re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True))))
    for root in roots:
        for path in root.rglob("*"):
            if path.is_file() and path.suffix in (".md", ".py", ".sh", ".c", ".h", ".cmd", ".ps1", ".inc"):
                body = path.read_text(encoding="utf-8", errors="ignore")
                hits.update(matcher.findall(body))
    return hits


def candidates():
    refs = markers()
    items = []
    for path in WORK.iterdir():
        # The generated full source tree has both upstream markers. Loose
        # codec experiments may contain unique result data, so retain them.
        if TEMP_TREE.fullmatch(path.name) and (path / "Makefile.globals").is_file() and (path / "platform/700D.115").is_dir():
            items.append(path)
    items.extend(p for p in QEMU.iterdir() if QEMU_TEMP.fullmatch(p.name))
    hits = references([p.name for p in items])
    return sorted(p for p in items if p.is_dir() and not p.is_symlink() and p.resolve() == p
                  and p.resolve() not in refs and p.name not in hits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for root in (WORK, QEMU):
        if root.resolve() != root or not root.is_dir():
            raise RuntimeError(f"Unexpected WSL root: {root}")
    if PROJECT != Path.cwd().resolve() or "WSL" not in os.uname().release.upper():
        raise RuntimeError("Run from project root in WSL")
    entries = []
    for path in candidates():
        if path.parent not in (WORK, QEMU):
            raise RuntimeError(f"Invalid target: {path}")
        size = int(subprocess.check_output(["du", "-s", "-B1", str(path)], text=True).split()[0])
        entries.append(dict(path=str(path), allocated_bytes=size))
    print(f"Candidate directories: {len(entries)}, {sum(x['allocated_bytes'] for x in entries)/2**30:.3f} GiB", flush=True)
    if not args.apply:
        for entry in entries:
            print(entry["path"])
        return
    args.report.mkdir(exist_ok=True, parents=True)
    with (args.report / "wsl-removed.json").open("x", encoding="utf8") as manifest:
        json.dump(entries, manifest, indent=2)
    with tarfile.open(args.report / "wsl-scratch-notes.tar.gz", "x:gz") as archive:
        for entry in entries:
            path = Path(entry["path"])
            for file in path.iterdir():
                if file.is_file() and not file.is_symlink() and file.stat().st_size < 10 * 1024**2:
                    if file.suffix in (".log", ".py", ".sh", ".c", ".h", ".patch", ".json", ".sha256"):
                        archive.add(file, arcname=f"{path.parent.name}/{path.name}/{file.name}")
    with (args.report / "wsl-pruned.log").open("x", encoding="utf8") as log:
        for entry in entries:
            path = Path(entry["path"])
            if path.parent not in (WORK, QEMU) or path.resolve() != path or path in markers():
                raise RuntimeError(f"Target changed: {path}")
            shutil.rmtree(path)
            if path.exists():
                raise RuntimeError(f"Could not remove {path}")
            log.write(f"{entry['allocated_bytes']} {path}\n")
            log.flush()
    print("PASS removed all candidate directories", flush=True)


if __name__ == "__main__":
    main()
