"""Physics acceptance tests, no X server or Skydive required."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
os.environ.setdefault('MUJOCO_GL','egl')
import unittest
import numpy as np
from ur5lab.plant import Plant,mj
from ur5lab.control import DT,desired,fk
from ur5lab.replay import commands,issue
from ur5lab.trace import Trace


class UR5eTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plant=Plant(visual=False)

    def setUp(self):
        self.t=self.plant
        self.t.reset(0)

    def trial(self,skip_rotation=False):
        seq=commands(self.t.judge.scene)
        tick=0
        for when,cmd in seq:
            n=round(when/DT)
            self.t.step(n-tick)
            tick=n
            if skip_rotation and 'z' in cmd:
                continue
            issue(self.t.ctrl,cmd)
        self.t.step(320)

    def test_six_dof(self):
        t=self.t
        self.assertEqual(t.model.nu,8)
        for command in ['xx','ii','jj','c','k','lll','z']:
            issue(t.ctrl,command)
            t.step(210)
            self.assertFalse(t.ctrl.blocked)
            tcp=t.data.site('tcp')
            np.testing.assert_allclose(tcp.xpos,t.ctrl.target[:3],atol=.00025)
            np.testing.assert_allclose(tcp.xmat.reshape(3,3),desired(t.ctrl.target),atol=.001)
            np.testing.assert_allclose(fk(t.data.qpos[:6])[0],tcp.xpos,atol=.0001)

    def test_twelve_layouts(self):
        for seed in range(12):
            with self.subTest(seed=seed):
                self.t.reset(seed)
                self.trial()
                self.assertTrue(self.t.judge.done)
                self.assertLess(self.t.judge.error,1.)
                self.assertFalse(self.t.ctrl.blocked)

    def test_no_yaw_is_not_success(self):
        self.trial(skip_rotation=True)
        self.assertTrue(self.t.judge.lifted)
        self.assertFalse(self.t.judge.done)
        self.assertGreater(self.t.judge.error,60)

    def test_two_real_pad_contacts_and_drop(self):
        t=self.t
        self.assertEqual(t.model.neq,0)
        for cmd,n in [('a'*16+'w'*7,260),('xx',220),('q'*28,240),(' ',180)]:
            issue(t.ctrl,cmd)
            t.step(n)
        names=[set(t.model.geom(i).name for i in c.geom) for c in t.data.contact]
        for pad in ('pad_a','pad_b'):
            self.assertIn({pad,'workpiece'},names)
        issue(t.ctrl,'e'*28)
        t.step(250)
        self.assertGreater(t.judge.xyz[2],.14)
        issue(t.ctrl,' ')
        t.step(240)
        self.assertAlmostEqual(t.judge.xyz[2],.025,places=3)
        self.assertFalse(t.judge.done)

    def test_empty_grip(self):
        t=self.t
        issue(t.ctrl,'q'*28)
        t.step(240)
        issue(t.ctrl,' ')
        t.step(140)
        issue(t.ctrl,'e'*28)
        t.step(230)
        self.assertLess(sum(t.data.qpos[6:8]),.015)
        self.assertFalse(t.judge.lifted)

    def test_no_mouse_motion_commands(self):
        from ur5lab.view import hit,BUTTONS
        self.assertEqual(set(BUTTONS),{'n','r','f'})
        for pt in [(380,522),(556,588),(1038,207),(1195,240),(1206,463),(1220,691)]:
            self.assertIsNone(hit(*pt))
        for key,(x,y,w,h,_) in BUTTONS.items():
            self.assertEqual(hit(x+w/2,y+h/2),key)

    def test_wasd_taps_hold_and_precision(self):
        t=self.t
        issue(t.ctrl,'x'*6)
        t.step(375)
        start=t.ctrl.target.copy()
        issue(t.ctrl,'dw')
        np.testing.assert_allclose(t.ctrl.target[:2],start[:2]+.010)
        issue(t.ctrl,'ASQ')
        np.testing.assert_allclose(t.ctrl.target[:3],start[:3]+[.009,.009,-.001])
        issue(t.ctrl,'E')
        self.assertAlmostEqual(t.ctrl.target[2],start[2])
        t.ctrl.key('a')
        t.step(120)
        t.ctrl.key('a',False)
        end=t.ctrl.target.copy()
        self.assertLess(end[0],start[0]-.020)
        t.step(120)
        np.testing.assert_array_equal(end,t.ctrl.target)
        np.testing.assert_allclose(t.data.site('tcp').xpos,end[:3],atol=.00025)

    def test_vertical_steps_holds_and_limits(self):
        t=self.t
        for key,mm in [('q',158),('Q',157),('e',162),('E',163),('e',168)]:
            issue(t.ctrl,key)
            t.step(120)
            self.assertAlmostEqual(t.ctrl.target[2]*1000,mm)
            self.assertAlmostEqual(t.data.site('tcp').xpos[2]*1000,mm,delta=.25)
        for fine in (False,True):
            start=t.ctrl.target[2]
            t.ctrl.key('q',fine=fine)
            t.step(48)  # A short press still produces exactly one step.
            self.assertAlmostEqual(start-t.ctrl.target[2],.001 if fine else .005)
            t.step(72)
            t.ctrl.key('q',False)
            stop=t.ctrl.target[2]
            expected=.001+.015*.24 if fine else .005+.080*.24
            self.assertAlmostEqual(start-stop,expected,delta=.0004)
            t.step(100)
            self.assertEqual(stop,t.ctrl.target[2])
        issue(t.ctrl,'q'*60)
        self.assertAlmostEqual(t.ctrl.target[2],.025)
        issue(t.ctrl,'e'*60)
        self.assertAlmostEqual(t.ctrl.target[2],.25)

    def test_success_logged_once_with_live_observations(self):
        t=self.t
        with TemporaryDirectory() as folder:
            path=Path(folder)/'run.jsonl'
            trace=Trace(path,'test')
            def sample():
                trace.sample(t.ctrl,t.judge,sum(t.data.qpos[6:8]))
            sample()
            self.trial()
            sample()
            self.assertTrue(t.judge.done)
            for keys,n in [('q'*28,240),(' ',180),('e'*20,230),('x',180)]:
                issue(t.ctrl,keys)
                t.step(n)
                sample()
                self.assertTrue(t.judge.done)
            self.assertGreater(t.judge.xyz[2],.10)
            self.assertAlmostEqual(t.judge.angle,-30,delta=1)
            events=[json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual([e['event'] for e in events],['start','success']+['command']*4)
            self.assertGreater(events[-1]['sim_time_s'],events[1]['sim_time_s'])
            np.testing.assert_allclose(events[-1]['part_m'],t.data.body('part').xpos)
            t.reset(0)
            self.assertFalse(t.judge.done)


if __name__=='__main__':
    unittest.main()
