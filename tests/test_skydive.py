"""Offline checks of the launcher. No live credentials, client, or network."""
from contextlib import ExitStack, redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import skydive


class LauncherTest(unittest.TestCase):
    def test_nested_display_only(self):
        with patch.dict(os.environ,{'DISPLAY':':1','WAYLAND_DISPLAY':'wayland-0',
                                   'SWAYSOCK':'host','XAUTHORITY':'host.auth'}):
            env=skydive.nested_env(':515','private.auth')
            self.assertEqual(env['DISPLAY'],':515')
            self.assertEqual(env['XAUTHORITY'],'private.auth')
            self.assertEqual(env['XDG_SESSION_TYPE'],'x11')
            self.assertNotIn('WAYLAND_DISPLAY',env)
            self.assertNotIn('SWAYSOCK',env)
            self.assertEqual(os.environ['DISPLAY'],':1')

    def test_stops_before_launch_if_desktop_missing(self):
        with patch.dict(os.environ,{'DISPLAY':''}),patch.object(skydive,'managed') as start,ExitStack() as stack:
            with self.assertRaises(RuntimeError):
                skydive.start_lab(stack,Path('.'),Path('unused'))
            start.assert_not_called()

    def test_digest_rejects_wrong_cached_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            shutil.copy(skydive.ROOT/'prepare-freefall.sh',path)
            (path/'Freefall-0.11.1-x86_64.AppImage').write_bytes(b'corrupt')
            with patch.dict(os.environ,{'PATH':'/usr/bin:/bin'}):
                result=subprocess.run(['sh',path/'prepare-freefall.sh','--path'],
                                      capture_output=True,timeout=3)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(result.stdout,b'')

    def test_replay_is_not_a_live_pass(self):
        result={'connected':False,'batches':0,'input_errors':0}
        rows=[dict(event=kind,session=1,actions=i)
              for i,kind in enumerate(('start','command','lift','success'))]
        skydive.score(result,rows)
        self.assertTrue(result['placed'])
        self.assertFalse(result['passed'])

    def test_protocol_markers_and_one_round_only(self):
        result={'connected':False,'batches':0,'input_errors':0}
        fixture=BytesIO(b'[ 2.31s] [SKYDIVE -> CLIENT] session.created: private\n'
                        b'[ 3.05s] [SKYDIVE -> CLIENT] computer.commands: private\n')
        with redirect_stdout(StringIO()) as printed:
            skydive.observe(fixture,result)
        self.assertNotIn('private',printed.getvalue()+str(result))
        rows=[dict(event=kind,session=1,actions=i)
              for i,kind in enumerate(('start','command','lift','success'))]
        skydive.score(result,rows)
        self.assertTrue(result['passed'])
        rows.append(dict(event='start',session=2,actions=0))
        skydive.score(result,rows)
        self.assertFalse(result['passed'])
