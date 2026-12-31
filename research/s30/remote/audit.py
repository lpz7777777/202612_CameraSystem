"""Offline evidence for 700D.115. Never opens a camera or a transport."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]
LOG = ROOT / 'private/studio-link/lease-tests/20261222-191916-373957/events.jsonl'


def historic(path):
    raw = path.read_bytes()
    records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    statuses = [e for e in records if e.get('event') == 'status' and e.get('magic') == 'SLK1']
    samples = [e for e in statuses if 'uptime_ms' in e]
    if len(samples) < 2 or {e['build'] for e in samples} != {'S29.2'}:
        raise ValueError('This test targets the archived S29.2 lease run only.')
    offsets = [e['uptime_ms'] for e in samples]
    gaps = [b-a for a, b in zip(offsets, offsets[1:])]
    if min(gaps) <= 0:
        raise ValueError('Non-monotonic sample times')
    return {
        'sha256': sha256(raw).hexdigest(),
        'samples': len(samples),
        'status_without_uptime': len(statuses)-len(samples),
        'span_ms': offsets[-1]-offsets[0],
        'max_gap_ms': max(gaps),
        'nonzero_count': {key: sum(e[key] != 0 for e in samples)
                          for key in ('busy', 'play', 'resumes', 'refused', 'state', 'queued')},
        'available_fields': sorted(set().union(*(e.keys() for e in samples)) - {'token'}),
    }


def binary(tree):
    build = tree / 'platform/700D.115/build'
    elf = build / 'magiclantern'
    sym = build / 'zip/ML/modules/700D_115.sym'
    exported = {line.split()[1] for line in sym.read_text().splitlines() if len(line.split()) == 2}
    # These signatures are for this S30 ARM build. Re-audit changed instructions
    # manually instead of inferring runtime behavior from a new compiler's output.
    patterns = {
        'get_gui_mode': ('0x26000', '0x58c'),
        'get_halfshutter_pressed': ('0x24000', '0x884'),
        'fake_simple_button': ('0x0000fffe', 'GUI_Control'),
        'SW1': ('prop_request_change_wait', '#1000', '0x80020015'),
        'SW2': ('prop_request_change_wait', '#1000', '0x80020016'),
        'lens_take_picture': ('#64', 'lens_wait_readytotakepic', 'mlu_lock_mirror_if_needed', 'call_veneer'),
    }
    for name, snippets in patterns.items():
        dump = subprocess.check_output(
            ['arm-none-eabi-objdump', '-d', '--disassemble=' + name, str(elf)], text=True)
        if name not in exported or not all(item in dump for item in snippets):
            raise ValueError('Check binary and symbol table manually for ' + name)
    return {
        'elf_sha256': sha256(elf.read_bytes()).hexdigest(),
        'exported_functions_with_matching_disassembly': sorted(patterns),
    }


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--tree', type=Path, help='Also inspect the local compiled S30 source tree.')
    args = cli.parse_args()
    result = {'s29b_lease': historic(LOG)}
    if args.tree:
        result['s30_local_arm'] = binary(args.tree)
    print(json.dumps(result, indent=2))
