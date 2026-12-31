"""Only synthetic child processes. Never invoke Canon or enumerate devices."""
import mmap
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import review


class PhaseTests(unittest.TestCase):
    def test_unknown_or_partial_record_is_ignored(self):
        for data in (None, bytes(4), b'\x06\x01\x35\x00', b'\x00\x00\x35\x35',
                     b'\xff\x00\x35\x35', b'\x09\x04\x35\x35'):
            self.assertEqual(review._sdk_phase(data),'')

    @unittest.skipUnless(os.name=='nt','Windows SDK parent')
    def test_timeout_without_stderr_no_retry(self):
        for phase,request,message in [(3,0,'打开会话'),(5,0,'读取拍摄属性'),(6,1,'调用结果未知'),
                                      (8,2,'关闭会话，快门接口返回成功'),(10,3,'快门接口返回错误')]:
            def fake(cmd,**kw):
                self.assertEqual(kw['timeout'],35)
                self.assertEqual(cmd[-1],'-SingleCapture')
                key=kw['env']['STUDIO_700D_PHASE']
                self.assertRegex(key,r'^[a-f0-9]{32}$')
                with mmap.mmap(-1,4,tagname='Local\\Studio700D_'+key) as child:
                    child[:]=bytes([phase,request,0x35,0x35])
                raise subprocess.TimeoutExpired(cmd,35,stderr=None)
            with self.subTest(phase=phase),patch.object(subprocess,'run',side_effect=fake) as run:
                with self.assertRaisesRegex(RuntimeError,message):
                    review.sdk(['-SingleCapture'],b'synthetic')
                run.assert_called_once()

    @unittest.skipUnless(os.name=='nt','Windows SDK parent')
    def test_preview_no_trace(self):
        data=b'\xff\xd8\x00\xff\xd9'
        with patch.dict(os.environ,STUDIO_700D_PHASE='not-an-id'), \
             patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],0,data)) as run, \
             patch.object(mmap,'mmap',side_effect=AssertionError('no capture trace')):
            self.assertEqual(review.read_jpeg(3220),data)
            self.assertNotIn('STUDIO_700D_PHASE',run.call_args.kwargs['env'])

    @unittest.skipUnless(os.name=='nt','Windows interop')
    def test_actual_x86_marker_writer_only(self):
        # Extract only the two tracing methods. No P/Invoke, Canon binary,
        # camera APIs or powershell script entry point in the child.
        text=Path(review.__file__).with_name('canon-info.ps1').read_text('utf8')
        methods=text[text.index('    static MemoryMappedViewAccessor Trace()'):
                     text.index('    public static string Inspect(')]
        self.assertNotIn('DllImport',methods)
        self.assertNotIn('Eds',methods)
        source="""Add-Type -TypeDefinition @'
using System;
using System.IO.MemoryMappedFiles;
public static class Marker {
""" + methods + """
    public static void Run() { using(var p=Trace()) Mark(p,8,2); }
}
'@
[Marker]::Run()
"""
        shell=Path(os.environ['WINDIR'])/'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
        key=os.urandom(16).hex()
        with mmap.mmap(-1,4,tagname='Local\\Studio700D_'+key) as page:
            child=subprocess.run([str(shell),'-NoProfile','-NonInteractive','-Command',source],
                env=dict(os.environ,STUDIO_700D_PHASE=key),timeout=12,creationflags=subprocess.CREATE_NO_WINDOW,
                check=True,capture_output=True)
            self.assertEqual(child.stdout,b'')
            self.assertEqual(page[:],b'\x08\x02\x35\x35')

if __name__=='__main__':
    unittest.main()
