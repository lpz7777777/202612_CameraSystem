#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reproducible offline self-test. Run with Python -B in the project WSL."""

from collections import Counter
import json
from guest import (
    Guest,
    Stock,
    READ,
    WRITE,
    JP_IRQ,
    JP_CALLS,
    HERE36,
    digest,
    IRQS,
    IRQ_ENABLED,
    SLOTS36,
)
from vector import reference

GOOD = ("normal", "race", "jp_first", "slow_reset")
DROPPED = dict(
    drain="deadline",
    abort_race="deadline",
    partial_race="deadline",
    partial_done="deadline",
    delayed_read="missing-read-completion",
    spurious="write-unconfirmed",
    bad_chroma="pixels",
    short="pixels",
)
BAD = dict(
    raced_after_grant="post-grant",
    lost_write="write-ack",
    lost_read="read-ack",
    cross_ack="write-ack",
    duplicate_read="read-ack",
    bad_reset="reset",
    no_reset="reset",
    not_ready="reset",
    busy_after_irq="channel-not-idle",
    failed_mask="irq-state",
    stale_vector="irq-state",
    late_notice="late-notice",
    overrun="guard",
    bad_input="source",
)


def repeat(raw, jpeg):
    # No service reinitialization, RAM restoration or callback table copy.
    # Only clear the host's observations and dirty the output between passes.
    t = Guest()
    t.setup(jpeg, raw, "normal")
    initial = (t.allocated.copy(), t.pool, t.sem.copy())
    results = []
    previous = None
    from guest import START, CAP

    for case in ["normal", "abort_race", "normal", "partial_done", "normal"]:
        t.uc.mem_write(START[WRITE], bytes([0xCC]) * CAP[WRITE])
        t.clears = []
        t.routes = []
        t.seen = []
        t.events = []
        t.test = case
        t.polls = 0
        t.reset_status = None
        t.rejected = None
        t.outcome = "quarantine"
        t.transfer = None
        row = t.attempt()
        assert row["result"] == ("accepted" if case == "normal" else "discarded")
        assert not t.unsafe() and not t.busy34()
        assert initial == (t.allocated, t.pool, t.sem)
        assert all(t.read(addr, 2) == (0, 0) for addr in SLOTS36.values())
        if case == "normal":
            if previous:
                assert previous == row["pixels"]
            previous = row["pixels"]
        results.append([case, row["result"]])
    return dict(
        sequence=results,
        static_allocation_and_semaphore_balance=True,
        note="Mock RTOS, one guest, no physical heap or cache conclusions.",
    )


def reset_sweep():
    """Isolate the stock reset check and cover its entire nine-bit status field."""
    from guest import JP

    class Probe(Guest):
        def trace(self, u, pc, sz, data):
            if pc == 0xFF2C30CC:
                assert self.val(JP) == 0x80000000
                self.write(JP, 0x01010000)
                self.write(JP + 0x30, self.status)
                return
            return super().trace(u, pc, sz, data)

    g = Probe()
    g.notices = []
    g.hold = 0
    results = []
    for status in range(512):
        g.status = status
        results.append(g.call34(0xFF2C30B4))
    assert results == [29] * 511 + [0]
    return dict(
        jp_control="0x01010000",
        cases=len(results),
        returned_29=results.count(29),
        only_success_at="0x1ff",
    )


def prove(raw, jpeg):
    expected = {k: ("accepted", None) for k in GOOD}
    expected.update({k: ("discarded", v) for k, v in DROPPED.items()})
    expected.update({k: ("quarantine", v) for k, v in BAD.items()})
    expected.update(busy=("refused", None))
    expected.update(
        {
            case: ("refused", "preflight")
            for case in ("busy_isr", "busy_slot", "busy_decoder", "busy_device")
        }
    )
    records = {}
    summary = None
    for case, want in expected.items():
        t = Guest()
        result = t.run(jpeg, raw, case)
        assert (result["result"], result["reason"]) == want, (case, result, want)
        if want[0] == "accepted":
            assert not t.busy and result["pixels"]
            assert result["pixels"] == records.get("normal", result)["pixels"]
        if case == "normal":
            s = Stock().scenario("normal", len(jpeg), True)
            assert s.code == 0 and not s.block and not s.assertion
            assert t.log == s.log and t.direct == s.direct and len(t.direct) > 0
            assert t.seen == s.seen and t.dma == s.dma and t.routes == s.routes
            assert t.targets == s.targets and t.registration == s.registration
            assert t.clears == [IRQS[READ], IRQS[WRITE], JP_IRQ] and s.clears == t.clears
            assert t.registration == {100: (0xFF2C3008, 0), 146: (0x11144, 25), 138: (0x10F90, 18)}
            assert t.irq_steps == s.irq_steps and t.info == s.info and t.events == s.events
            summary = dict(
                bus_writes=len(t.log),
                direct_accesses=len(t.direct),
                descriptor_sets=len(t.dma),
                routes=t.routes,
                starts=t.seen,
                trace_hash=digest(json.dumps([t.log, t.direct], separators=(",", ":")).encode()),
                callbacks=[(arg, hex(fn)) for arg, fn in t.targets],
                jpeg_callbacks=list(map(hex, JP_CALLS)),
                interrupt_handlers={n: hex(pc) for n, (pc, arg) in t.registration.items()},
                enabled_bytes={n: hex(IRQ_ENABLED + n) for n in t.registration},
                shadow_slots={ch: hex(addr) for ch, addr in SLOTS36.items()},
            )
        if case == "slow_reset":
            assert t.polls == 10 and not t.reset_status
        if case == "no_reset":
            assert t.polls == 10 and t.reset_status == 29
        if case in ("bad_reset", "not_ready"):
            assert t.polls == 1 and t.reset_status == 29
        if case == "cross_ack":
            assert t.val(t.handle + 4) == 2 and WRITE in t.busy
        records[case] = result
        print(case, *want, flush=True)
    return dict(
        rom="EOS 700D.115 local hash-checked ROM1",
        physical_device_accessed=False,
        hardware_pixels_verified=False,
        hardware_idle_verified=False,
        software_peripheral="Independent baseline 4:2:2 decoder + floating point IDCT",
        reference="IJG 10 JDCT_ISLOW, planar",
        vector=dict(jpeg_bytes=len(jpeg), jpeg_sha256=digest(jpeg), planar_sha256=digest(raw)),
        stock_vs_independent=summary,
        reuse=repeat(raw, jpeg),
        reset_status_sweep=reset_sweep(),
        counts=Counter(x["result"] for x in records.values()),
        experiments=records,
    )


if __name__ == "__main__":
    _, raw, jpeg = reference()
    report = prove(raw, jpeg)
    (HERE36 / "report.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    print(len(report["experiments"]), report["counts"])
