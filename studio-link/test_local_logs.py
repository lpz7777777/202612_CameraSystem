"""Offline only. Test local fixture selection and Tk controller without starting Tk."""
import json
from pathlib import Path
import queue
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import desktop
import link_client as link
import local_logs


class LocalHistory(unittest.TestCase):
    def setUp(self):
        # Fail immediately if any test accidentally requests a device.
        for key in ('enumerate_devices', 'WpdDevice'):
            guard = patch.object(link, key, side_effect=AssertionError('USB attempted'))
            guard.start()
            self.addCleanup(guard.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.logs = self.home / 'logs'
        folder = Path(link.control('offline')['path'])
        self.lines = (folder / 'S28.LOG').read_bytes().splitlines(keepends=True)

    def snapshot(self, seq, parts=None, **metadata):
        d = self.logs / f'20261222-191827-{seq:06d}'
        files = {'ML/FILM/S28.LOG': self.lines[-1], 'CRASH00.LOG': b'test'} if parts is None else parts
        index = {}
        for name, data in files.items():
            link.persist(d, name, data)
            index[name] = link.sha(data).hex()
        meta = dict(format='SLK1', model=700115, kind='logs', sha256=index)
        meta.update(metadata)
        link.persist(d, 'manifest.json', json.dumps(meta).encode())
        return d

    def test_sample_until_successful_download(self):
        for stage in ('no directory', 'no rows', 'unfinished'):
            if stage == 'no rows':
                self.snapshot(1, {'CRASH00.LOG': b'x'})
            if stage == 'unfinished':
                self.snapshot(2).joinpath('manifest.json').unlink()
            with patch.object(link, 'HOME', self.home):
                result = desktop.desktop_control('offline')
            self.assertEqual(result['feed'], 'sample')
            self.assertEqual(result['rows'], link.control('offline')['rows'])
            self.assertEqual(len(result['rows']), 5)

    def test_latest_timestamp_segment_order_and_source_labels(self):
        newest = self.snapshot(2, {'ML/FILM/S28A.LOG': self.lines[-1],
                                   'ML/FILM/S28.LOG': self.lines[-2]})
        self.snapshot(1)
        with patch.object(link, 'HOME', self.home):
            result = desktop.desktop_control('offline')
        self.assertEqual(result['path'], str(newest))
        self.assertEqual(result['feed'], 'archive')
        self.assertEqual(len(link.control('offline')['rows']), 5)
        app = desktop.Desktop.__new__(desktop.Desktop)
        app.poll = False
        app.status = {}
        app.action = 'offline'
        app.finished(False, result)
        self.assertEqual([r['photo'] for r in app.rows], ['IMG_3182.JPG', 'IMG_3181.JPG'])
        self.assertEqual(app.feed, 'archive')
        app.action = 'logs'
        app.finished(False, result)
        self.assertEqual(app.feed, 'logs')

    def test_skip_bad_downloads_as_units(self):
        good = self.snapshot(1)
        self.snapshot(2, kind='backup')
        self.snapshot(3, model=700113)
        self.snapshot(4, format='SLK2')
        self.snapshot(5, {'ML/FILM/S28.LOG': self.lines[-1][:-1]})
        self.snapshot(6, {'ML/FILM/S28.LOG': b'bad\n'})
        self.snapshot(7, {'ML/FILM/S28A.LOG': self.lines[-1]})
        self.snapshot(8, sha256={'../not-a-log': 'a' * 64})
        self.snapshot(9).joinpath('CRASH00.LOG').write_bytes(b'altered')
        self.snapshot(10).joinpath('CRASH00.LOG').unlink()
        self.snapshot(11).joinpath('ML/FILM/S28A.LOG').write_bytes(self.lines[-1])
        self.snapshot(12).joinpath('manifest.json').write_bytes(b'{')
        self.snapshot(13).joinpath('manifest.json').write_bytes(b'{"kind":1,"kind":2}')
        self.snapshot(14).joinpath('manifest.json').unlink()
        result = local_logs.latest(self.logs)
        self.assertEqual(result['path'], str(good))
        self.assertEqual(len(result['rows']), 1)
        self.assertIn('跳过 13', result['message'])

    def test_cr2_active_excludes_hold(self):
        # 3186 had a 7.840 s gap inside rawms. Wait already appears separately.
        row = dict(dec=12255, lut=20208, enc=15523, active_ms=60467, wait=16580,
                   rawms=18624, crpart=dict(prepare_ms=33, copy_ms=6261,
                                             verify_ms=4461, commit_ms=29))
        view = desktop.history_row(row)
        self.assertEqual(view['cr_active_ms'], 10784)
        self.assertEqual(view['rest'], 1697)
        self.assertEqual(sum(view[k] for k, _, _ in desktop.STAGES) + view['rest'],
                         row['active_ms'])
        self.assertEqual(view['rawms'], row['rawms'])
        self.assertEqual(desktop.history_row(dict(rawms=400))['cr_active_ms'], 400)


class Lease(unittest.TestCase):
    def setUp(self):
        app = self.app = desktop.Desktop.__new__(desktop.Desktop)
        app.events = queue.Queue()
        app.root = Mock()
        app.draw = Mock()
        app.start = Mock(side_effect=AssertionError('unexpected device request'))
        app.poll = True
        app.status = dict(token=42, write=1, busy=0, ttl=50, battery=2)
        app.display_ttl = 50
        app.modal = app.reauthorize = app.closing = app.dirty = False
        app.action = None
        app.path = None
        app.rows = []
        app.next_poll = time.monotonic() + 100
        app.last_update = time.monotonic()

    def test_s30_counters_in_mixed_log(self):
        raw=link.control('offline')['rows'][0]
        self.assertEqual(desktop.development_details(desktop.history_row(raw)),'')
        base=Path(link.control('offline')['path'])/'S28.LOG'
        line=base.read_bytes().splitlines()[0]
        pair=b' jp30=2/4/1310/74/100/122/122/305/520 cr30=3/8/5/256/1600/81/100/205'
        mixed=line+b'\n'+line.replace(b' latency=',pair+b' latency=')+b'\n'
        old,new=link.parse_rows(mixed)
        self.assertNotIn('jp30',old)
        detail=desktop.development_details(desktop.history_row(new))
        for label in ('独立双页','0.520','已满八页','256 KiB','尝试恢复'):
            self.assertIn(label,detail)
        with self.assertRaises(ValueError):
            link.parse_rows(mixed.replace(b' cr30=',b' bad30='))
        with self.assertRaises(ValueError):
            link.parse_rows(mixed.replace(b' cr30=3/8',b' cr30=3/9'))

    def test_read_and_write_gates(self):
        app = self.app
        self.assertTrue(app.ready(True))
        app.last_update -= 6
        self.assertTrue(app.ready())
        self.assertFalse(app.ready(True))
        app.status['busy'] = 1
        self.assertFalse(app.ready())
        app.status['busy'] = 0
        app.last_update -= 45
        self.assertFalse(app.ready())
        app.tick()
        self.assertFalse(app.poll)
        self.assertIn('拔线', app.note)
        self.assertIn('Read', app.note)

    def test_long_grant_needs_live_token_and_write_permission(self):
        app = self.app
        app.status.update(ttl=0,persistent=1)
        app.last_update -= 90000
        app.tick()
        self.assertTrue(app.poll and app.ready(True))
        app.status.update(write=0)
        self.assertTrue(app.ready())
        self.assertFalse(app.ready(True))
        app.status.update(token=0,write=1)
        self.assertFalse(app.ready())
        self.assertFalse(app.ready(True))

    def test_expired_status_cancels_pending_action(self):
        app = self.app
        app.action = 'status'
        app.followup = 'logs'
        app.finished(False, dict(status={'token': 0, 'write': 0}))
        self.assertIsNone(app.followup)
        self.assertTrue(app.reauthorize)
        self.assertFalse(app.poll or app.ready())

    def test_controls_follow_permissions_without_tk(self):
        app = self.app
        app.c, app.text, app.font = Mock(), Mock(), Mock()
        app.c.winfo_width.return_value = 900
        app.c.winfo_height.return_value = 600
        app.font.return_value.measure.return_value = 64
        app.s, app.controls, app.backend = 1, {}, 'wpd'
        app.hover = app.focus = app.source = app.index = None
        app.code, app.feed, app.offset = '', 'archive', 0
        app.commit_note('ok')
        app.draw = desktop.Desktop.draw.__get__(app)
        for write, ttl in [(0, 120), (1, 120), (1, 0)]:
            app.status.update(write=write, ttl=ttl)
            app.draw()
            self.assertEqual('logs' in app.controls, ttl > 0)
            for key in desktop.WRITES:
                self.assertEqual(key in app.controls, bool(write and ttl))
        app.end_lease()
        app.draw()
        self.assertNotIn('logs', app.controls)
        self.assertTrue(any('Read' in str(c) for c in app.text.mock_calls))

    def test_transfer_never_prompts_unplug_until_finished(self):
        app = self.app
        app.action = 'logs'
        app.started = app.last_update = time.monotonic() - 70
        app.tick()
        self.assertTrue(app.poll)
        self.assertFalse(app.reauthorize or app.ready())
        app.finished(False, dict(status=app.status, rows=[], path='downloaded/logs'))
        app.tick()
        self.assertTrue(app.reauthorize)
        self.assertFalse(app.poll)
        self.assertIn('downloaded/logs', app.detail)


if __name__ == '__main__':
    unittest.main()
