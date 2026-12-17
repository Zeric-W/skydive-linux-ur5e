"""Exercise the desktop's actual GLFW registrations without a display server."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import glfw as gl
os.environ.setdefault('MUJOCO_GL','egl')
from ur5lab.__main__ import bind_input
from ur5lab.control import DT
from ur5lab.plant import Plant
from ur5lab.replay import commands
from ur5lab.view import hit


@unittest.skipUnless(hasattr(gl,'PLATFORM_NULL') and gl.get_version()>=(3,4,0),
                     'GLFW 3.4 is needed for display-free input tests')
class DesktopInputTest(unittest.TestCase):
    def test_camera_clicks_and_keyboard_trial(self):
        gl.init_hint(gl.PLATFORM,gl.PLATFORM_NULL)
        self.addCleanup(gl.init_hint,gl.PLATFORM,gl.ANY_PLATFORM)
        self.assertTrue(gl.init())
        self.addCleanup(gl.terminate)
        gl.window_hint(gl.CLIENT_API,gl.NO_API)
        win=gl.create_window(1280,800,'GripLab controls',None,None)
        self.assertTrue(win)
        t=Plant(visual=False)
        bind_input(win,t,SimpleNamespace(),hit,lambda:None)
        # Clearing a callback returns the actual function registered with GLFW.
        key=gl.set_key_callback(win,None)
        click=gl.set_mouse_button_callback(win,None)
        move=gl.set_cursor_pos_callback(win,None)
        focus=gl.set_window_focus_callback(win,None)
        self.assertIsNone(gl.set_scroll_callback(win,None))
        for pos in [(380,522),(556,588),(1038,207),(1195,240),(1206,463),(1220,691)]:
            with patch.object(gl,'get_cursor_pos',return_value=pos):
                for button in (gl.MOUSE_BUTTON_LEFT,gl.MOUSE_BUTTON_RIGHT):
                    click(win,button,gl.PRESS,0)
                    move(win,1000,160)
                    click(win,button,gl.RELEASE,0)
        self.assertEqual(t.ctrl.actions,0)
        key(win,gl.KEY_W,0,gl.PRESS,gl.MOD_SHIFT)
        self.assertAlmostEqual(t.ctrl.target[1],-.054)
        focus(win,False)
        self.assertFalse(t.ctrl.keys)
        key(win,gl.KEY_R,0,gl.PRESS,0)
        tick=0
        for when,cmd in commands(t.judge.scene):
            n=round(when/DT)
            t.step(n-tick)
            tick=n
            for ch in cmd:
                code=gl.KEY_SPACE if ch==' ' else getattr(gl,'KEY_'+ch.upper())
                for action in (gl.PRESS,gl.REPEAT,gl.RELEASE):
                    key(win,code,0,action,gl.MOD_SHIFT if ch.isupper() else 0)
        t.step(350)
        self.assertTrue(t.judge.done)
        self.assertGreater(t.data.site('tcp').xpos[2],.160)
        key(win,gl.KEY_Q,0,gl.PRESS,0)
        t.step(120)
        key(win,gl.KEY_Q,0,gl.RELEASE,0)
        self.assertNotIn('q',t.ctrl.keys)
        t.step(120)
        self.assertAlmostEqual(t.data.site('tcp').xpos[2],.139,delta=.001)
        key(win,gl.KEY_D,0,gl.PRESS,0)
        key(win,gl.KEY_D,0,gl.RELEASE,0)
        t.step(120)
        self.assertAlmostEqual(t.data.site('tcp').xpos[0],.170,delta=.001)
        self.assertTrue(t.judge.done)
        key(win,gl.KEY_N,0,gl.PRESS,0)
        self.assertFalse(t.judge.done)
        self.assertEqual(t.seed,1)
