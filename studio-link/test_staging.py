"""No device access. Check the two restricted 700D USB exercises."""
import io
import struct
import tempfile
import unittest
from contextlib import nullcontext,redirect_stdout
from pathlib import Path
from unittest.mock import Mock,patch
import link_client as link
import note_trial
import trial


class Staging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Source checkouts contain no deployable images. Reproduce only the
        # note from its three inputs. packages() still verifies its pinned SHA.
        if link.RELEASE.exists():
            cls.release,cls.marked,cls.add,cls.undo=note_trial.packages()
            return
        note=b''.join((link.ROOT/'firmware'/path).read_bytes()
                      for path in ('link/notice.txt','s29a/notice.txt','s28/READ.ME'))
        with patch.object(link,'local_release',return_value={trial.NOTE:note}):
            cls.release,cls.marked,cls.add,cls.undo=note_trial.packages()

    def test_wrong_model_never_reaches_device(self):
        dev=Mock()
        with self.assertRaises(RuntimeError):
            link.Session(dev).upload(trial.payload(self.release))
        dev.exchange.assert_not_called()

    def test_manifest_integrity(self):
        self.assertEqual(link.check_bundle(self.add),[1018])
        self.assertEqual(link.check_bundle(self.undo),[1018])
        for off,n in [(4,0),(8,8),(12,2),(16,1019),(16,1003),(16,1001),(20,1),(24,0)]:
            blob=bytearray(self.add[:-32])
            struct.pack_into('<I',blob,off,n)
            with self.assertRaises(RuntimeError):
                link.check_bundle(bytes(blob)+link.sha(blob))
        blob=self.undo[:-33]+b'!'
        with self.assertRaises(RuntimeError):
            link.check_bundle(blob+link.sha(blob))
        with self.assertRaises(RuntimeError):
            link.check_bundle(self.add[:-1]+bytes([self.add[-1]^1]))

    def mock_session(self):
        s=Mock(token=99)
        s.status.return_value=dict(build='S29.2',battery=2,write=1,busy=0,
                                   queued=0,error=0,ttl=60,received=0)
        s.info.return_value=None
        return s

    def test_persistent_transfer_and_revoke(self):
        good=dict(build='S30.1',token=99,ttl=0,write=1,persistent=1,busy=0,battery=2)
        for change in (dict(write=0),dict(persistent=0),dict(token=0),dict(busy=1),dict(battery=1)):
            session=self.mock_session()
            session.status.return_value=dict(good,**change)
            with self.assertRaises(RuntimeError):
                link.Session.upload(session,self.add)
            session.call.assert_not_called()
        session=self.mock_session()
        n=len(self.add)
        session.status.side_effect=[dict(good,received=0),dict(good,received=n)]
        session.read.return_value=self.add
        session.info.side_effect=[None,n]
        self.assertEqual(link.Session.upload(session,self.add),self.add[-32:-26].hex())
        self.assertTrue(all(args.args[0]==4 for args in session.call.call_args_list))

    def test_late_slot_change_is_preserved(self):
        for n,received in ((1,0),(None,1),(4096,4096)):
            s=self.mock_session()
            s.status.return_value.update(build='S35',received=received)
            s.info.return_value=n
            with self.assertRaisesRegex(RuntimeError,'原样保留'):
                link.Session.upload(s,self.add,require_empty=True)
            s.call.assert_not_called()

    def test_default_release_matches_reported_build(self):
        for build,folder in [('S29.2','s29b'),('S30','s30'),('S30.1','s30a'),('S30.2','s30b'),('S35','s35'),('S35.1','s35a'),('S36','s36'),('S36.1','s36a'),('S38.1','s38a'),('S39','s39')]:
            self.assertEqual(link.device_release(dict(build=build)).name,'700D.115-'+folder)
        with self.assertRaises(RuntimeError):
            link.device_release(dict(build='unknown'))

    def test_refusal_reads_status_once_without_replaying_action(self):
        for cmd in (4,5):
            for code in link.IO_REASONS:
                dev=Mock()
                status=link.json.dumps(dict(magic='SLK1',build='S30.2',token=42,io=code)).encode()
                dev.exchange.side_effect=[(0x2002,None,None),(0x2001,None,status)]
                s=link.Session(dev)
                s.token=42
                with self.assertRaisesRegex(RuntimeError,f'io={code}'):
                    s.call(cmd)
                self.assertEqual([x.args[0][0] for x in dev.exchange.call_args_list],[cmd,1])

    def test_failed_diagnostic_keeps_original_error(self):
        dev=Mock()
        dev.exchange.side_effect=[(0x2002,None,None),TimeoutError('offline')]
        with self.assertRaisesRegex(RuntimeError,'0x2002'):
            link.Session(dev).call(5)
        self.assertEqual(dev.exchange.call_count,2)

    def test_preflight_rejects_changes(self):
        for key,bad in [('ttl',44),('busy',1),('received',1),('battery',1),
                        ('queued',1),('error',1),('write',0),('build','other')]:
            s=self.mock_session()
            s.status.return_value[key]=bad
            for fn in [lambda:trial.preflight(s,b''),lambda:note_trial.verify_slot(s,None)]:
                with self.assertRaises(RuntimeError):
                    fn()
            s.call.assert_not_called()
            s.upload.assert_not_called()
        s=self.mock_session()
        with self.assertRaises(RuntimeError):
            trial.preflight(s,b'',100)

    def test_resumed_prefix_mismatch_stops_before_any_more_writes(self):
        s=self.mock_session()
        s.status.return_value['received']=s.info.return_value=4096
        s.read.return_value=bytes(4096)
        with self.assertRaises(RuntimeError):
            trial.preflight(s,trial.payload(self.release)[:4096],99)
        s.call.assert_not_called()

    def test_no_replay_after_lost_ack(self):
        s=self.mock_session()
        s.call.side_effect=TimeoutError('ACK')
        s.collect.return_value=(Path('backup'),self.release,[],37)
        connect=Mock(return_value=nullcontext(s))
        with tempfile.TemporaryDirectory() as tmp,patch.object(link,'HOME',Path(tmp)), \
             patch.object(link,'local_release',return_value=self.release),redirect_stdout(io.StringIO()):
            with self.assertRaises(TimeoutError):
                trial.run(connect)
        connect.assert_called_once()
        self.assertEqual(s.call.call_count,1)
        self.assertEqual(s.call.call_args.args[0],4)

    def test_never_clear_unrelated_slot(self):
        for action,package in [('restore',self.add),('finish',self.undo),('mark',self.add)]:
            s=self.mock_session()
            s.info.return_value=len(package)
            s.read.return_value=bytes(len(package))
            with patch.object(note_trial,'packages',return_value=(self.release,self.marked,self.add,self.undo)):
                with self.assertRaises(RuntimeError):
                    note_trial.step(s,action)
            s.call.assert_not_called()
            s.upload.assert_not_called()

    def test_cli_does_not_print_grant(self):
        r={'status':{'token':12345,'write':1}}
        self.assertEqual(link.public_result(r)['status'],{'authorized':True,'write':1})
        self.assertEqual(r['status']['token'],12345)


if __name__=='__main__':
    unittest.main()
