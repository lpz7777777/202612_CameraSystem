"""Bind the unmodified S35 virtual fixtures to the S36 -> S36.1 release pair."""
from pathlib import Path


def load(scope):
    entry = Path(scope["__file__"]).resolve()
    original = entry.parents[2] / "s35/tests" / entry.name
    source = original.read_text(encoding="utf-8")
    # Keep all old/new release references separate, including the two distinct
    # Make version strings used for the handoff and transport callbacks.
    labels = ("s35", "S35", "s34", "S34")
    counts = {"body.py": (3, 1, 3, 1), "suite.py": (1, 2, 0, 0),
              "virtual.py": (8, 5, 3, 1)}
    if tuple(source.count(key) for key in labels) != counts[entry.name]:
        raise RuntimeError("Recheck S35 fixture version labels: " + original.name)
    for key, value in zip(labels, ("s36a", "S36.1", "s36", "S36")):
        source = source.replace(key, value)
    if entry.name == "virtual.py":
        key = 'Path(__file__).with_name("handoff.inc")'
        if source.count(key) != 1:
            raise RuntimeError("Missing shared handoff fixture")
        source = source.replace(key, '(ROOT/"firmware/s35/tests/handoff.inc")')
    # __file__ continues to point at this version's entry, so child processes
    # use the new adapter and all reports go under s36a-tests.
    exec(compile(source, str(original), "exec"), scope)
