#!/usr/bin/env bash
# Link the same scratch executable as S28, with S30 replacing the S28 test slot.
set -euo pipefail
export HERE=$(cd "$(dirname "$0")" && pwd -P)
export S28=$(realpath "$HERE/../../s28/accel")
d=$(realpath "$1")
python3 - "$S28/link.sh" <<'PY' | bash -s -- "$d" --release
from pathlib import Path
import sys
src=Path(sys.argv[1]).read_text()
for a,b in [
    ('here=$(cd "$(dirname "$0")" && pwd -P)','here="$S28"'),
    ('link s28 build/700D.115-s28/ML/FILM/JSTREAM.MO',
     'link old build/700D.115-s29b/ML/FILM/JSTREAM.MO\n    link s28 "$tmp/jstream.merged"')]:
    if src.count(a)!=1: raise ValueError(a)
    src=src.replace(a,b)
print(src)
PY
sha256sum "$d/jstream.merged" >> "$d/modules.sha256"
