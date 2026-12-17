"""Exercise the physical display selection separately from the Freefall target."""
import os
import unittest
from unittest.mock import patch
from ur5lab import displays

DESKTOP = """Screen 0: minimum 8 x 8, current 4480 x 1440, maximum 32767 x 32767
DP-0 disconnected (normal left inverted right x axis y axis)
DP-1 connected primary 2560x1440+0+0 (normal left inverted right x axis y axis)
    2560x1440  60.00*+
HDMI-0 connected 1920x1080+2560+360 (normal left inverted right x axis y axis)
HDMI-1 connected (normal left inverted right x axis y axis)
"""
NESTED = 'default connected 1280x800+0+0 0mm x 0mm'


@patch.dict(os.environ, {'DISPLAY':':1.0'})
class MonitorTest(unittest.TestCase):
    def select(self,x,y,layout=DESKTOP):
        pos=f'X={x}\nY={y}\nSCREEN=0\nWINDOW=10\n'
        with patch.object(displays,'query',side_effect=[pos,layout]):
            return displays.current_screen()

    def test_right_monitor_even_when_primary_is_left(self):
        target=self.select(2560,360)
        self.assertEqual(target.name,'HDMI-0')
        self.assertEqual(target.placement(),(1280,800,2880,500))
        self.assertEqual(self.select(2559,360).name,'DP-1')
        with patch.object(displays,'query') as call:
            displays.move_to_screen(target,'42')
            call.assert_called_once_with('xdotool','windowmove','--','42','2880','500')

    def test_negative_origin_and_small_display(self):
        target=self.select(-40,200,'eDP-1 connected 1366x768-1366+0')
        w,h,x,y=target.placement()
        self.assertEqual(w*10,h*16)
        self.assertTrue(target.contains(x,y,w,h))
        self.assertLessEqual(x+w,0)

    def test_mirror_or_gap_never_falls_back_to_primary(self):
        with self.assertRaises(RuntimeError):
            self.select(3000,200)
        with self.assertRaises(RuntimeError):
            self.select(100,100,DESKTOP.replace('+2560+360','+0+0'))

    def test_capture_accepts_only_one_nested_output(self):
        with patch.object(displays,'query',return_value=NESTED) as call:
            for invalid in ('',':1',':1.0'):
                with self.assertRaises(RuntimeError):
                    displays.check_nested({'DISPLAY':invalid},(1280,800))
            call.assert_not_called()
            env={'DISPLAY':':515'}
            displays.check_nested(env,(1280,800))
            self.assertEqual(call.call_args.kwargs['env'],env)
            call.return_value=DESKTOP
            with self.assertRaises(RuntimeError):
                displays.check_nested(env,(1280,800))

    def test_guard_ignores_pointer_but_blocks_straddling_or_unplugging(self):
        target=self.select(3000,700)
        pos='X=2880\nY=500\nWIDTH=1280\nHEIGHT=800\nSCREEN=0'
        with patch.object(displays,'query',side_effect=[DESKTOP,pos]) as call:
            displays.guard(target,'42')
            self.assertFalse(any('getmouselocation' in c.args for c in call.call_args_list))
        with patch.object(displays,'query',side_effect=[DESKTOP,pos.replace('2880','2559')]):
            with self.assertRaises(RuntimeError):
                displays.guard(target,'42')
        with patch.object(displays,'query',return_value=DESKTOP.replace('HDMI-0 connected','HDMI-0 disconnected')):
            with self.assertRaises(RuntimeError):
                displays.guard(target,'42')
