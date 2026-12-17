"""Render observations from the real MuJoCo poses, including a cache refresh."""
import os
import unittest
import numpy as np
os.environ.setdefault('MUJOCO_GL','egl')
from ur5lab.plant import Plant
from ur5lab.view import View, WRIST
from ur5lab.replay import issue
from ur5lab.studio import projection
from griplab.controls import VIEW, BAR, HEIGHT


class MaterialTest(unittest.TestCase):
    def test_appearance_preserves_pose_and_target(self):
        plant=Plant()
        wood=None
        for seed in (0,1,2):
            with self.subTest(appearance=seed):
                plant.reset(0)
                view=View(plant,headless=True,fast=(seed==1),appearance=seed)
                try:
                    self.assertIsNotNone(view.studio)
                    for layout in (0,2,5,0):
                        plant.reset(layout)
                        plant.step(20)
                        before=plant.data.qpos.copy()
                        view.render()
                        frame=view.pixels()
                        np.testing.assert_array_equal(before,plant.data.qpos)
                        self.assertEqual(view.studio.c.error,'GL_NO_ERROR')
                        if not layout:
                            band=frame[385:412,314:364].astype(float)
                            if wood is None:
                                wood=band
                            elif seed:
                                self.assertGreater(np.mean(np.abs(wood-band)),12)
                            else:
                                np.testing.assert_array_equal(wood,band)
                        _,lens=projection(view.scene)
                        for part in (False,True):
                            point=(plant.data.body('part').xpos if part else
                                   plant.data.geom('goal0').xpos)
                            clip=lens.T@np.r_[point,1.]
                            x,y=clip[:2]/clip[3]
                            u=round(VIEW*(1+x)/2)
                            v=round(BAR+(HEIGHT-BAR)*(1-y)/2)
                            rgb=frame[v-18:v+18,u-18:u+18].astype('i2')
                            r,g,b=rgb.transpose(2,0,1)
                            mask=((r>g+36)&(g>b+12) if part else
                                  (g>r+36)&(b>r+25))
                            self.assertGreater(mask.sum(),80,(layout,part))
                finally:
                    view.close()

    def test_wrist_follows_hand_and_sees_grasp(self):
        t=Plant()
        m,d=t.model,t.data
        cam_id=m.camera('wrist').id
        self.assertEqual(m.cam_bodyid[cam_id],m.body('right_hand').id)
        x,y,w,h=WRIST
        for native,fast in [(False,True),(False,False),(True,True)]:
            with self.subTest(native=native,fast=fast):
                t.reset(0)
                v=View(t,headless=True,native=native,fast=fast)
                def capture():
                    before=d.qpos.copy()
                    v.render()
                    np.testing.assert_array_equal(d.qpos,before)
                    eye,_=projection(v.wrist_scene,w,h)
                    np.testing.assert_allclose(eye,d.cam_xpos[cam_id],atol=1.e-6)
                    camera=v.wrist_scene.camera[0]
                    rotation=d.cam_xmat[cam_id].reshape(3,3)
                    np.testing.assert_allclose(camera.forward,-rotation[:,2],atol=1.e-6)
                    np.testing.assert_allclose(camera.up,rotation[:,1],atol=1.e-6)
                    return v.pixels()[y:y+h,x:x+w].astype('i2')

                def orange(img):
                    r,g,b=img.transpose(2,0,1)
                    return (r>g+55)&(g>b+12)

                try:
                    initial=capture()
                    issue(t.ctrl,'xxiij')
                    t.step(230)
                    self.assertGreater(np.abs(capture()-initial).mean(),5)
                    t.reset(0)
                    np.testing.assert_array_equal(capture(),initial)
                    issue(t.ctrl,'a'*16+'w'*7+'xx')
                    t.step(300)
                    above=capture()
                    self.assertGreater(orange(above).sum(),900)
                    issue(t.ctrl,'q'*28)
                    t.step(230)
                    low=capture()
                    self.assertGreater(orange(low).sum(),orange(above).sum()*2)
                    issue(t.ctrl,' ')
                    t.step(160)
                    closed=capture()
                    self.assertGreater(np.abs(low-closed).mean(),3)
                    self.assertGreater(orange(closed).sum(),5000)
                    if v.studio:
                        # Link culling must preserve the exact image.
                        v.studio.bounds.draw=lambda batch,links,lens: batch.render()
                        np.testing.assert_array_equal(capture(),closed)
                        self.assertEqual(v.studio.c.error,'GL_NO_ERROR')
                finally:
                    v.close()
