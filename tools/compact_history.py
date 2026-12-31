"""Consolidate identical, read-only historical camera archives on NTFS.

All original paths remain valid. Do not include the newest full backup or the
newest field snapshot, active work trees, release builds, or rollback packages.
Run from the intended project. The JSONL report records each old timestamp.
"""
from collections import defaultdict
import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import stat
import uuid


ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / "private/backups"
CAMERA = ROOT / "private/camera"
RECORDS = ROOT / "private/organization"


def verified_path(path, base):
    if not path.is_absolute() or not path.is_relative_to(base):
        raise RuntimeError(f"Outside archive: {path}")
    for item in (path, *path.parents):
        if item == ROOT.parent:
            break
        st = item.lstat()
        if stat.S_ISLNK(st.st_mode) or st.st_file_attributes & 0x400:
            raise RuntimeError(f"Reparse point: {item}")
    if not path.is_file() or path.resolve() != path:
        raise RuntimeError(f"Not an ordinary archive file: {path}")
    return path


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backup_groups():
    groups = defaultdict(list)
    manifests = sorted(BACKUPS.glob("before-*.json"), key=lambda p: p.stat().st_mtime_ns)
    manifests = [p for p in manifests if not p.name.endswith(("-plan.json", "-verified.json"))]
    # Exclude the most recent by date in the filename, regardless of copy time.
    latest = max(manifests, key=lambda p: p.stem.rsplit("-", 2)[-2:])
    print(f"Independent latest backup: {latest.stem}", flush=True)
    for manifest in manifests:
        if manifest == latest:
            continue
        base = manifest.with_suffix("")
        for row in json.loads(manifest.read_text(encoding="utf-8-sig")):
            relative = PureWindowsPath(row["Path"])
            if relative.drive or relative.root or ".." in relative.parts:
                raise RuntimeError(f"Invalid manifest path: {relative}")
            path = verified_path(base.joinpath(*relative.parts), BACKUPS)
            if path.stat().st_size != row["Size"]:
                raise RuntimeError(f"Size mismatch: {path}")
            groups[(row["SHA256"].lower(), row["Size"], str(relative).casefold())].append(path)
    return groups


def photograph_groups():
    candidates = defaultdict(list)
    fields = sorted(RECORDS.glob("s*-field"), key=lambda p: p.stat().st_mtime_ns)
    # The latest S29.1 field evidence is intentionally left independent.
    bases = [CAMERA] + [p / "card" for p in fields if p.name != "s29a-field"]
    for base in bases:
        if not base.is_dir():
            continue
        for directory, dirs, files in os.walk(base, followlinks=False):
            dirs[:] = [n for n in dirs if not os.lstat(Path(directory) / n).st_file_attributes & 0x400]
            for name in files:
                path = Path(directory) / name
                if path.suffix.casefold() in (".cr2", ".jpg", ".jpeg"):
                    verified_path(path, base)
                    candidates[(name.casefold(), path.stat().st_size)].append(path)
    groups = defaultdict(list)
    for (name, size), paths in candidates.items():
        if len(paths) < 2:
            continue
        for path in paths:
            groups[(sha(path), size, name)].append(path)
    return groups


def consolidate(groups, log, apply):
    saved = 0
    count = 0
    for (digest, size, _), paths in groups.items():
        if len(paths) < 2 or size < 4096:
            continue
        paths.sort(key=lambda p: (p.stat().st_nlink == 1, str(p)))
        source = paths[0]
        if sha(source) != digest:
            raise RuntimeError(f"Hash mismatch: {source}")
        for path in paths[1:]:
            old = path.stat()
            if os.path.samefile(source, path):
                continue
            if sha(path) != digest:
                raise RuntimeError(f"Hash mismatch: {path}")
            # Calculate physical bytes only when this was the last name for the old file.
            freed = size if old.st_nlink == 1 else 0
            if apply:
                temporary = path.with_name(f".compact-{uuid.uuid4().hex}.tmp")
                os.link(source, temporary)
                try:
                    if not os.path.samefile(source, temporary) or path.stat().st_ino != old.st_ino:
                        raise RuntimeError("File changed during consolidation")
                    entry = dict(path=str(path.relative_to(ROOT)), source=str(source.relative_to(ROOT)),
                                 sha256=digest, bytes=freed, original_mtime_ns=old.st_mtime_ns)
                    os.replace(temporary, path)
                    if not os.path.samefile(source, path):
                        raise RuntimeError(f"Hardlink verification failed: {path}")
                    log.write(json.dumps(entry, ensure_ascii=False) + "\n")
                    log.flush()
                finally:
                    temporary.unlink(missing_ok=True)
            saved += freed
            count += 1
            if count % 500 == 0:
                print(f"{count} duplicates, {saved / 2**30:.2f} GiB", flush=True)
    return count, saved


def main():
    if os.name != "nt" or ROOT != Path.cwd().resolve():
        raise SystemExit("Run in Windows from the camera project root")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    with args.report.open("x", encoding="utf-8") as log:
        for name, groups in (("full backups", backup_groups), ("historical photo snapshots", photograph_groups)):
            count, saved = consolidate(groups(), log, args.apply)
            print(f"{name}: {count} duplicates, {saved / 2**30:.3f} GiB", flush=True)


if __name__ == "__main__":
    main()
