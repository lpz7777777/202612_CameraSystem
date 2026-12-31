# SPDX-License-Identifier: GPL-2.0-or-later
"""User-space only. Autonomous orchestration of 700D.115 ARM guest routines.
No device access, camera build, ROM patches, OS deployment or MMIO.
"""

from pathlib import Path
import sys
from hashlib import sha256

from peripheral import decoder, compare
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

HERE36 = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE36.parents[1] / "s34/decode"))
from thumb import (  # noqa: E402 - load project guest after locating it
    Thumb,
    BASE,
    R,
    READ,
    WRITE,
    JP,
    DEC,
    STATE,
    SLOTS,
    FALLBACK,
    INIT,
    SUITE,
    IMAGE,
    OUTPUT,
    TRY,
    ASYNC,
    FREE,
    IDS,
    QUEUE,
    word,
    start,
    end,
    RAM,
    REG,
    UNREG,
    dma_count,
)
from fixture import JP_RAM  # noqa: E402 - loaded by thumb

JP_IRQ = 100
IRQS = {READ: 146, WRITE: 138}
START = {READ: IMAGE & ~0x40000000, WRITE: OUTPUT & ~0x40000000}
CAP = {READ: 16384, WRITE: 38400}
DESC = 0x98000
G = 4096
GUARD = b"\xa5" * G
SLOTS36 = {ch: SLOTS + ch * 32 for ch in IRQS}
JP_CALLS = (word(0x400984), word(0x400980), word(0x40097C))


def digest(b):
    return sha256(b).hexdigest()


VECTOR_BASE = 0x40000000
IRQ_ENABLED = word(0xC7C4C)
INTC = word(0xC7C50)
assert INTC == 0xC0200000


class Reject(Exception):
    pass


class Guest(Thumb):
    isolated = True

    def trace(self, u, pc, sz, data):
        a, b, c, d = (u.reg_read(R + i) for i in range(4))
        if 0x10F78 <= pc < 0x11274:
            if pc in (0x11144, 0x10F90):
                self.irq_steps.append((pc, a, self.val(SLOTS36[a])))
            if pc in (0x11204, 0x11140):
                self.targets.append((a, b))
            return
        if (
            0xFF480948 <= pc < 0xFF480A84
            or 0xFF480C70 <= pc < 0xFF480CA8
            or 0xFF480E20 <= pc < 0xFF4811C4
            or 0xFF5F266C <= pc < 0xFF5F2820
        ):
            return
        if pc == 0x13344:
            self.bindings[b] = (c, d)
            self.registration[b] = (c, d)
        if pc == 0x13368:
            self.clears.append(a)
            self.bindings.pop(a, None)
        if (
            0x13344 <= pc < 0x13388
            or 0x133E8 <= pc < 0x13448
            or 0xFF0C154C <= pc < 0xFF0C1590
            or 0xFF0C10DC <= pc < 0xFF0C111C
            or 0xFF0C7B44 <= pc < 0xFF0C7C18
        ):
            return
        if self.isolated and pc == ASYNC:
            raise AssertionError("unexpected queue")
        if pc == 0xFF2C30CC and self.in_reset:
            self.polls += 1
            if self.test == "no_reset" or (self.test == "slow_reset" and self.polls < 10):
                return
            if self.test in ("bad_reset", "not_ready"):
                self.write(JP, 0 if self.test == "not_ready" else 0x01010000)
                self.write(JP + 0x30, 0x1FE if self.test == "bad_reset" else 0x1FF)
                return
        if self.isolated and pc == 0x62D8:
            raise AssertionError("unexpected wait")
        if pc == 0x6220:
            assert self.sem.pop(a) == 0
        if pc in REG + UNREG:
            assert self.val(self.handle + 4) == 2
        return super().trace(u, pc, sz, data)

    def intc(self):
        self.direct = []

        def monitor(u, kind, addr, n, value, user_data):
            self.direct.append((kind, addr, n, value))

        for a, b in [
            (JP, JP + G - 1),
            (INTC, INTC + 2 * G - 1),
            (VECTOR_BASE, VECTOR_BASE + G - 1),
            (word(0x48141C), word(0x48141C) + G - 1),
        ]:
            self.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, monitor, None, a, b)
        self.uc.mem_map(VECTOR_BASE, G)
        self.uc.mem_map(INTC, 2 * G)
        self.uc.mem_map(word(0x48141C), G)
        self.enter(0xFF0C7B44, 512)
        assert self.val(word(0xC7C48)) == 512

    def setup(self, jpeg, ref, test):
        self.test = test
        self.in_reset = False
        self.polls = 0
        self.clears = []
        self.bindings = {}
        self.registration = {}
        self.targets = []
        self.irq_steps = []
        self.events = []
        self.reset_status = None
        self.busy = set()
        self.rejected = None
        self.transfer = None
        self.outcome = "quarantine"
        self.assertion = self.irq = None
        self.notices = []
        self.actions = []
        self.scales = []
        self.info = []
        self.callbacks = []
        self.attempts = []
        self.routes = []
        self.reader = {}
        self.cbr = {}
        self.event_mask = 0
        self.dma = {}
        self.jp_reset = 0
        self.fault = "normal"
        self.uc.mem_write(start, RAM)
        self.uc.mem_write(end, bytes(0xA1000 - end))
        self.intc()
        self.capacity = CAP[READ]
        self.ref = ref
        self.jpeg = jpeg
        assert 12288 < len(jpeg) <= self.capacity and len(ref) == CAP[WRITE]
        self.source = jpeg.ljust(CAP[READ], b"\0")
        for ch, p in START.items():
            length = CAP[ch] + 2 * G
            self.uc.mem_map(p - G, (length + G - 1) & -G)
            self.uc.mem_write(
                p - G, GUARD + (self.source if ch == READ else bytes([0xCC]) * CAP[ch]) + GUARD
            )
        self.write(INIT, word(0x3C5D94), 33, word(0x3C5D98), 22, 14, READ, WRITE, 0, 5, 0)
        self.enter(BASE + 0x400044, INIT)
        self.write(STATE, 1, self.call34(0x9FA4, 0, 0))
        assert self.read(DEC + 128, 2) == (READ, WRITE)
        self.hw = {v: k for k, v in self.base.items()}

    def invoke(self, irq):
        handler = self.val(VECTOR_BASE + 4 * irq)
        argument = self.val(VECTOR_BASE + 2048 + 4 * irq)
        assert self.uc.mem_read(IRQ_ENABLED + irq, 1)[0] == 1
        assert (handler, argument) == self.bindings[irq]
        self.enter(handler, argument, irq=True)
        assert not self.assertion

    def channel(self, ch, status, clear=True):
        m = SLOTS36[ch]
        mode = self.val(m)
        a = self.hw[ch]
        self.reg[a + 0x30] = status
        n = len(self.targets)
        self.invoke(IRQS[ch])
        self.events.append([ch, mode, status, len(self.targets) - n])
        assert self.irq_steps[-1][1:] == (ch, mode)
        if len(self.targets) > n:
            ptr = self.targets[-1][1]
            assert ptr in self.read(m + 8, 3) and ptr != FALLBACK
            if clear:
                self.busy.discard(ch)
                self.reg[a] = 0  # synthetic idle supplied by the device model
        return len(self.targets) - n

    def unsafe(self):
        if any(self.val(DEC + k) for k in (0, 20, 76, 80)):
            return True
        if self.read(QUEUE, 2) != (QUEUE, QUEUE) or any(self.sem.values()):
            return True
        for irq in (JP_IRQ, IRQS[READ], IRQS[WRITE]):
            if self.val(VECTOR_BASE + 4 * irq) or self.uc.mem_read(IRQ_ENABLED + irq, 1)[0]:
                return True
        return any(
            self.read(SLOTS36[ch] + 8, 3) != (FALLBACK,) * 3 or self.reg.get(self.hw[ch], 0) != 0
            for ch in IRQS
        )

    def acquire(self):
        if self.test == "busy_isr":
            self.uc.mem_write(IRQ_ENABLED + JP_IRQ, bytes([1]))
        if self.test == "busy_slot":
            self.write(SLOTS36[READ] + 8, 0xFF5F3360)
        if self.test == "busy_decoder":
            self.write(DEC + 80, 1)
        if self.test == "busy_device":
            self.reg[self.hw[WRITE]] = 1
        if self.unsafe():
            self.outcome = "refused"
            self.rejected = "preflight"
            assert not self.seen and not self.changes
            return False
        if self.test == "busy":
            self.other = self.make([0x10007])
            assert self.call34(TRY, self.other) == 0
        r = self.call34(TRY, self.handle)
        if r:
            assert r == 13 and not self.seen and self.busy34() == [0x10007]
            assert self.read(QUEUE, 2) == (QUEUE, QUEUE)
            assert not self.read(DEC, 1)[0] and not self.registration
            self.outcome = "refused"
            return False
        assert self.val(self.handle + 4) == 2 and self.busy34() == sorted(IDS)
        if self.test == "raced_after_grant":
            self.write(DEC + 80, 1)
        if self.unsafe():
            # FREE clears channel state. Do not invoke it on top of a new owner.
            self.rejected = "post-grant"
            assert not self.seen and self.val(self.handle + 4) == 2
            return False
        return True

    def launch(self):
        # Mirror the thumbnail driver's data contract, skipping its asynchronous
        # admission and shared cleanup waits. The guest has no other service users.
        self.write(DESC, 1, 0, 0, 0, 0, SUITE, len(self.jpeg))
        self.enter(0xFF40124C, word(0x3F9960), 0)
        self.enter(0xFF40125C, word(0x3F9960), 0)
        self.enter(0xFF3FFFD8, DESC)
        self.write(DEC + 88, *self.read(DEC + 128, 4))
        self.write(DEC + 32, *self.read(DEC + 48, 4))
        self.enter(0xFF480E20, *self.read(DEC + 116, 2))
        self.enter(0xFF480E90, 57)
        self.write(0xF0000, JP_CALLS[2], 0)
        self.enter(0xFF2C37E8, JP_CALLS[0], 0, JP_CALLS[1], 0)
        self.enter(0xFF2C3144)
        self.enter(0xFF5F3690, READ, SUITE, 0)
        self.enter(0x115F0, READ, 5)
        for i, pc in enumerate([0xFF5F397C, 0xFF5F3AB4, 0xFF5F3A18]):
            self.enter(pc, READ, word(0x400988 + 4 * i), 0)
        self.enter(0xFF480C70)
        self.enter(0xFF2C3668, len(self.jpeg))
        self.enter(0xFF5F37A4, READ, self.val(DEC + 96))
        self.write(DEC + 80, 1)
        assert self.read(JP_RAM + 84, 3) == JP_CALLS
        assert self.val(JP) == 1 and self.val(JP + 36) == len(self.jpeg)
        assert self.seen == [(READ, 0x50000, START[READ], CAP[READ])]
        self.busy.add(READ)
        source = self.dma[self.hw[READ] + 12]
        assert source == (0, (511 << 16) | 32, 0, 0, 0, 0, 0, 0)
        self.stream = bytes(self.uc.mem_read(self.seen[0][2], dma_count(source)))
        assert self.stream == self.source
        if self.test == "race":
            owner = self.make([0x10007])
            assert self.call34(TRY, owner) == 13 and self.busy34() == sorted(IDS)

    def phase_done(self):
        s = self.val(STATE + 4)
        assert self.sem[s] == 1
        self.sem[s] -= 1
        assert self.val(DESC + 4) == 0

    def image(self):
        self.launch()
        if self.test not in (
            "delayed_read",
            "lost_read",
            "abort_race",
            "duplicate_read",
            "cross_ack",
        ):
            assert self.channel(READ, 1) == 1 and self.val(DEC + 8) == 1
        self.write(JP, 0x300)
        self.write(JP + 0x44, 0x200)
        self.write(JP + 0x80, 160 | (120 << 16), 0x308, 0, 0x21)
        self.invoke(JP_IRQ)
        assert self.read(DESC + 8, 2) == (160, 120) and self.val(DEC + 64) == 1
        self.phase_done()
        self.write(DESC + 36, 1, OUTPUT, 160, 0, 0, 1, 1, 1, 1, 1, 1)
        self.enter(0xFF400F9C, DESC)
        self.enter(0xFF4010E0)
        assert self.routes == [(READ, 5), (WRITE, 3)]
        assert self.val(JP) == 2 and self.val(DEC + 20) == 1
        assert self.seen[-1] == (WRITE, 0, START[WRITE], CAP[WRITE])
        assert self.dma[self.hw[WRITE] + 12] == (
            14 << 16,
            (7 << 16) | 320,
            (7 << 16) | 320,
            0,
            0,
            0,
            0,
            0,
        )
        self.busy.add(WRITE)
        if self.test in (
            "lost_write",
            "lost_read",
            "abort_race",
            "drain",
            "partial_race",
            "duplicate_read",
            "cross_ack",
            "partial_done",
        ):
            self.rejected = "deadline"
            return
        dest = self.seen[-1][2]
        blob = decoder(self.stream)
        if self.test == "bad_chroma":
            buf = bytearray(blob)
            buf[::4], buf[2::4] = blob[2::4], blob[::4]
            blob = bytes(buf)
        if self.test == "overrun":
            self.uc.mem_write(dest + len(blob), b"\0")
        if self.test == "bad_input":
            self.uc.mem_write(START[READ], b"\0")
        for y in range(120 - (self.test == "short")):
            self.uc.mem_write(dest + y * 320, blob[y * 320 : y * 320 + 320])
        for c in "JW" if self.test == "jp_first" else "WJ":
            if c == "J":
                self.write(JP + 0x44, 0x400)
                self.invoke(JP_IRQ)
            else:
                status = 0 if self.test == "spurious" else 1
                assert self.channel(WRITE, status, self.test != "busy_after_irq") == 1
                if status != 1:
                    self.rejected = "write-unconfirmed"
                assert self.val(DEC + 4)
        self.phase_done()
        if self.test == "delayed_read":
            self.rejected = "missing-read-completion"

    def drain_read(self):
        missing = not self.val(DEC + 8)
        if missing:
            for pc in [0xFF5F397C, 0xFF5F3AB4, 0xFF5F3A18]:
                self.enter(pc, READ, word(0x400A4C), 0)
        self.enter(0xFF480A58)
        if missing:
            self.enter(0xFF5F3914, READ)  # explicit suite abort, not implied by a timeout
            assert self.val(SLOTS36[READ]) == 1
            if self.test == "abort_race":
                assert self.channel(READ, 1) == 0
                assert self.reg[self.hw[READ] + 52] == 3
            if self.test != "lost_read":
                assert self.channel(READ, 0) == 1
                if self.test == "duplicate_read":
                    assert self.channel(READ, 0) == 1
            self.acknowledge(READ)
        self.assert_idle(READ)

    def drain_write(self):
        if not self.val(DEC + 4):
            for pc in REG:
                self.enter(pc, WRITE, word(0x400A50), 0)
            self.enter(0x1192C, WRITE)
            assert self.val(SLOTS36[WRITE]) == 2
            if self.test == "partial_race":
                assert self.channel(WRITE, 0) == 0
            if self.test == "cross_ack":
                assert self.channel(READ, 0) == 1
                assert self.sem[self.val(DEC + 104)] == 1 and not self.val(DEC + 4)
            elif self.test != "lost_write":
                assert self.channel(WRITE, 1 if self.test == "partial_done" else 4) == 1
            self.acknowledge(WRITE)
        self.assert_idle(WRITE)

    def acknowledge(self, ch):
        sem = self.val(DEC + 104)
        observed = self.val(DEC + (8 if ch == READ else 4))
        if self.sem[sem] != 1 or observed != 1:
            raise Reject("read-ack" if ch == READ else "write-ack")
        self.sem[sem] -= 1

    def assert_idle(self, ch):
        if ch in self.busy or self.reg[self.hw[ch]] != 0:
            raise Reject("channel-not-idle")

    def teardown(self):
        self.drain_read()
        self.in_reset = True
        self.reset_status = self.call34(0xFF2C30B4)
        self.in_reset = False
        if self.reset_status:
            raise Reject("reset")
        for pc in (
            0xFF5F05C8,
            0xFF5F2310,
            0xFF5F1C4C,
            0xFF5F0844,
            0xFF5F1E54,
            0xFF5F0D68,
            0xFF5F069C,
        ):
            self.enter(pc)
        self.enter(0xFF480E5C, *self.read(DEC + 116, 2))
        self.drain_write()
        self.enter(0xFF4006F4)
        self.enter(0xFF4006DC)
        for pc in [0xFF5F39D4, 0xFF5F3C0C, 0xFF5F3A70]:
            self.enter(pc, READ)
        for pc in UNREG:
            self.enter(pc, WRITE)
        self.enter(0xFF2C381C)
        if self.test == "late_notice":
            # Negative control only. A cached target is delivered behind the IRQ
            # masking boundary, to show why masking is insufficient by itself.
            self.enter(word(0x400A4C), 0, irq=True)
        if self.test == "failed_mask":
            self.uc.mem_write(IRQ_ENABLED + IRQS[WRITE], b"\x01")
        if self.test == "stale_vector":
            self.write(VECTOR_BASE + JP_IRQ * 4, self.registration[JP_IRQ][0])
        assert not self.cbr and not self.bindings and sorted(self.clears) == [100, 138, 146]
        for irq in self.registration:
            if self.val(VECTOR_BASE + 4 * irq) or self.uc.mem_read(IRQ_ENABLED + irq, 1)[0]:
                raise Reject("irq-state")
            # The argument is not reset by DryOS.
            assert self.val(VECTOR_BASE + 2048 + 4 * irq) == self.registration[irq][1]
        for ch in IRQS:
            assert self.read(SLOTS36[ch] + 8, 3) == (FALLBACK,) * 3
            self.assert_idle(ch)
        assert self.read(JP_RAM + 84, 3) == tuple(word(x) for x in [0x2C354C, 0x2C3550, 0x2C3554])
        for ch, p in START.items():
            if self.uc.mem_read(p - G, G) != GUARD or self.uc.mem_read(p + CAP[ch], G) != GUARD:
                raise Reject("guard")
        if self.uc.mem_read(START[READ], CAP[READ]) != self.source:
            raise Reject("source")
        if any(self.sem.values()):
            raise Reject("late-notice")
        if self.val(self.handle + 4) != 2 or self.busy34() != sorted(IDS):
            raise Reject("ownership")
        self.write(DEC + 76, 0, 0)
        self.write(DEC + 20, 0)
        self.enter(0x6220, self.val(DEC + 104))
        self.write(DEC, 0)
        assert self.call34(FREE, self.handle) == 0
        assert self.val(self.handle + 4) == 3 and not self.busy34()
        assert not self.hold and self.read(QUEUE, 2) == (QUEUE, QUEUE)

    def run(self, jpeg, ref, test):
        self.setup(jpeg, ref, test)
        return self.attempt()

    def attempt(self):
        if self.acquire():
            self.image()
            try:
                self.teardown()
            except Reject as e:
                self.rejected = str(e)
                assert self.val(self.handle + 4) == 2 and self.busy34() == sorted(IDS)
            else:
                if not self.rejected:
                    out = bytes(self.uc.mem_read(START[WRITE], CAP[WRITE]))
                    diffs = compare(out, self.ref)
                    self.transfer = dict(digest=digest(out), differences=diffs)
                    if any(d["maximum"] > 1 for d in diffs.values()):
                        self.rejected = "pixels"
                self.outcome = "discarded" if self.rejected else "accepted"
        assert not self.assertion
        return dict(
            result=self.outcome,
            reason=self.rejected,
            disable_calls=list(self.clears),
            status=self.reset_status,
            polls=self.polls,
            handle=self.val(self.handle + 4),
            dma_irq=self.events,
            pixels=self.transfer,
        )


class Stock(Guest):
    """Re-run Canon's unmodified dedicated caller and compare transactions.
    Use the same modeled peripheral status and real ISR addresses.
    """

    isolated = False

    def prepare(self):
        self.in_reset = False
        self.clears = []
        self.bindings = {}
        self.registration = {}
        self.targets = []
        self.irq_steps = []
        self.events = []
        self.busy = set()
        self.intc()
        super().prepare()
        self.hw = {v: k for k, v in self.base.items()}

    def event(self):
        assert self.phase
        phase = self.phase
        self.phase = None
        if phase == 0xFF3F9848:
            assert self.channel(READ, 1) == 1
            self.write(JP, 0x300)
            self.write(JP + 0x44, 0x200)
            self.write(JP + 0x80, 160 | (120 << 16), 0x308, 0, 0x21)
        else:
            assert phase == 0xFF3FA15C
            assert self.channel(WRITE, 1) == 1
            self.write(JP + 0x44, 0x400)
        self.invoke(JP_IRQ)
        sem = self.val(STATE + 4)
        assert self.sem[sem] == 1
        self.sem[sem] -= 1
        return 0
