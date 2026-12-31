"""Add the S9 theme shortcut to a Magic Lantern tree with S8 already applied."""
from pathlib import Path
import subprocess


def apply(src):
    """Accept either the upstream src directory or its parent."""
    src = Path(src)
    if not (src / "menu.c").is_file():
        src = src / "src"
    patch = Path(__file__).resolve().parents[1] / "firmware/s9/quick/theme.patch"
    opts = ["patch", "--batch", "--forward", "--fuzz=0", "-p2", "-i", str(patch)]
    # Verify the complete set of S8 contexts first, without leaving .rej files.
    subprocess.run([*opts, "--dry-run", "--silent"], cwd=src, check=True)
    subprocess.run(opts, cwd=src, check=True)


if __name__ == "__main__":
    apply(Path.cwd())
