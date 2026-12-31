#!/usr/bin/env python3
"""Private offline ARM replay only. No camera access, no real objects or files."""
from pathlib import Path
from hashlib import sha256
import json
from textwrap import dedent

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'private/organization/s36-tests/memory'
ORIGIN = ROOT/'research/s35/cache/check.py'


def harness():
    # Reuse the exact original VM, ROM digest check, audited counter, empty
    # callbacks, and list/allocator constructors. Build just the S35 counter.
    assert __debug__
    src = ORIGIN.read_bytes()
    assert sha256(src).hexdigest() == '006fce8f3209644c3e3ecdd204420d6b3b783a5d279ac705cc2d49eceaffb225'
    source = src.decode().split('\ndef add(')[0]
    source = (source[:source.index('cli=argparse.')] + source[source.index('rom=(root/'):])
    source = (source[:source.index('release=tree/')] +
              "native=0x123400  # synthetic heap start, no production binary required\n" +
              dedent(source[source.index('    with tempfile.TemporaryDirectory() as td:'):source.index('assert native==')])
              .replace('TemporaryDirectory()', 'TemporaryDirectory(dir=output)') +
              source[source.index('assert native=='):])
    env = dict(__file__=str(ORIGIN), output=OUT)
    exec(compile(source, str(ORIGIN), 'exec'), env)
    return env


class Replay:
    """Observe a private list of synthetic ID/reference pairs, never a real heap."""
    def __init__(self, env):
        self.env = env
        self.get = env['get']
        self.put = env['put']
        self.call = env['call']
        self.trim = []
        env['vm'].hook_add(env['UC_HOOK_CODE'], self.observe, None, 0xff0eeffc, 0xff0eeffc)

    def observe(self, uc, pc, n, opaque):
        self.trim.append(uc.reg_read(self.env['regs'][0]))

    def restart(self):
        self.env['init']()
        self.issued = self.complete = 0
        self.rows = []
        self.refs = {}
        self.cache, self.create = set(), set()
        self.trim.clear()
        self.snapshot()

    def entries(self, base):
        # The VM owns these list nodes. IDs are exactly those generated below.
        result = {}
        count = self.get(base+12)
        assert count <= 640
        anchor = prev = base+4
        for _ in range(count):
            ptr = self.get(prev)
            assert self.env['native'] + 24 <= ptr <= 0x13f7b8 - 44 and not (ptr & 7)
            assert self.get(ptr+4) == prev
            key = self.get(ptr+16)
            assert key in self.refs and key not in result
            result[key] = self.get(ptr+36)
            assert self.refs[key] == result[key]
            prev = ptr
        assert self.get(prev) == anchor and self.get(anchor+4) == prev
        return set(result)

    def snapshot(self):
        m = self.env['m']
        c, p = (self.get(self.env[x]+12) for x in ('cache', 'creating'))
        assert c+p <= 640
        self.env['snapshot'](c | p<<16)
        assert self.get(m+32) == c+p and self.get(m+28) == (c+p)*64
        return c,p

    def add(self, refs):
        self.issued += 1
        for tag, ref in zip((7,8,9),refs,strict=True):
            key = self.issued*16 + tag
            self.refs[key] = ref
            self.create.add(key)
            self.put(self.env['sp'],0,0,ref,0)
            assert self.call(0xff227fd4,self.env['creating'],key,0,0) == 0
            assert self.snapshot() == (len(self.cache),len(self.create))

    def move(self):
        self.complete += 1
        group = self.complete*16
        batch = {group+tag for tag in (7,8,9)}
        assert batch <= self.create
        c,p = self.snapshot()
        self.trim.clear()
        assert self.call(0xff0f0a18,group) == 0
        assert self.trim == ([c-90] if c > 90 else []), (c,self.trim)
        self.create -= batch
        assert self.create == self.entries(self.env['creating'])
        after = self.entries(self.env['cache'])
        assert batch <= after and after <= self.cache | batch
        gone = sorted(self.cache - after)
        assert all(not self.refs[k] for k in gone), (self.complete,gone)
        self.cache = after
        size, delay = self.snapshot()
        assert (size,delay) == (len(self.cache),len(self.create))
        self.rows.append(dict(group=self.complete, cache_before=c, create_before=p, request=sum(self.trim),
                              evicted=gone, cache=size, create=delay, pinned=sum(self.refs[k] != 0 for k in after),
                              node_peak_bytes=self.get(self.env['m']+24)))

    def run(self, total, policy, depth=1):
        self.restart()
        for j in range(1,total+1):
            self.add(policy(j))
            if j >= depth:
                self.move()
        while self.complete < total:
            self.move()
        assert not self.create and len(self.rows) == total
        last = self.rows[-1]
        summary = dict(groups=total, depth=depth, final=last['cache'], pinned=last['pinned'],
                       max_both=max(x['cache_before']+x['create_before'] for x in self.rows),
                       peak_node_bytes=last['node_peak_bytes'],
                       first_request=next((x['group'] for x in self.rows if x['request']),None),
                       first_eviction=next((x['group'] for x in self.rows if x['evicted']),None),
                       evictions=sum(len(x['evicted']) for x in self.rows),
                       first_victims=next((x['evicted'] for x in self.rows if x['evicted']),[]))
        assert summary['final'] + summary['evictions'] == total*3
        return dict(summary=summary,rows=self.rows)


def run():
    OUT.mkdir(exist_ok=True,parents=True)
    model = Replay(harness())
    clear = (0,0,0)
    hold = (1,1,1)
    scenarios = {
        'clear': (128,lambda j: clear),
        'pinned': (128,lambda j: hold),
        'oldest_pinned': (128,lambda j: hold if j==1 else clear),
        'tag8_pinned': (128,lambda j: (0,1,0)),
        'first_32_pinned': (128, lambda j: hold if j<=32 else clear),
        'create_ahead': (128,lambda j: clear,8),
        'tag8_and_7_pinned': (128,lambda j: (1,1,0)),
        'bursty': (128,lambda j: (int(j%4==1),int(j%7 in (0,1)),int(j%12==5)),4),
    }
    results = {}
    for name,test in scenarios.items():
        case = results[name] = model.run(*test)
        print(name, case['summary'],flush=True)
    # An independent expected outcome for each workload. A request of 3
    # does not imply exactly 3 victims when only part of each ID can be freed.
    expected = {
        'clear': (93,0,96,6144,32,[23,24,25]),
        'pinned': (384,384,384,24640,None,[]),
        'oldest_pinned': (93,3,96,6144,32,[39,40,41]),
        'tag8_pinned': (130,128,132,8448,32,[23,25,39,41]),
        'first_32_pinned': (99,96,102,6528,34,[535,536,537]),
        'create_ahead': (93,0,117,7488,32,[23,24,25]),
        'tag8_and_7_pinned': (257,256,258,16512,32,[25,41,57]),
        'bursty': (91,80,105,6720,32,[25,39,40,41]),
    }
    assert expected.keys() == results.keys()
    for name,case in results.items():
        r = case['summary']
        assert r['first_request'] == 32
        assert (r['final'],r['pinned'],r['max_both'],r['peak_node_bytes'],
                r['first_eviction'],r['first_victims']) == expected[name]
        assert all(v['request']==0 for v in case['rows'][:31])
        assert case['rows'][31]['request']==3
    assert all(r['cache']==min(r['group']*3,93) for r in results['clear']['rows'])
    assert all(r['cache']==r['group']*3 for r in results['pinned']['rows'])
    assert all(r['cache']==r['group']+2 for r in results['tag8_pinned']['rows'][91:])
    assert all(r['cache']==92+(r['group']%2) for r in results['tag8_pinned']['rows'][31:91])
    assert all(r['cache']==min(r['group']*3,93) for r in results['create_ahead']['rows'])
    assert results['create_ahead']['rows'][29]['cache_before']==87
    assert results['create_ahead']['rows'][29]['create_before']==24
    (OUT/'pressure.json').write_text(json.dumps(results,separators=(',',':'))+'\n')
    (OUT/'summary.json').write_text(json.dumps({k:v['summary'] for k,v in results.items()},indent=2)+'\n')
    print('PASS bounded list counters, synthetic IDs and references, ARM allocator totals, trim requests')


if __name__ == '__main__':
    run()
