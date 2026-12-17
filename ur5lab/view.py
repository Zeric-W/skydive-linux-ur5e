"""Desktop and EGL rendering use the same MuJoCo camera and control panel."""
import math
import warnings
import numpy as np
from griplab.ui import Pen, INK, TEXT, DIM, LINE, MINT, PANEL, ORANGE, SANS, MONO, keycap
from griplab.controls import WIDTH, HEIGHT, VIEW, BAR, viewport
from .plant import mj
from .control import yaw_of

# The same 4:3 sensor rectangle is used in both graphics backends.
WRIST = (972,120,288,216)  # left, top, width, height
BUTTONS={
    'n':(901,14,110,40,'换一局'), 'r':(1021,14,110,40,'重置'), 'f':(1141,14,114,40,'全屏'),
}


def hit(x,y):
    for k,(u,v,w,h,_) in BUTTONS.items():
        if u<=x<=u+w and v<=y<=v+h:
            return k


class Panel(Pen):
    def __init__(self):
        super().__init__()
        self.arr = np.ndarray((HEIGHT,WIDTH,4),np.uint8,buffer=self.image.get_data())

    def draw(self,t,fps,mouse,demo):
        ctrl,judge=t.ctrl,t.judge
        tip=t.data.site('tcp')
        r=tip.xmat.reshape(3,3)
        yaw=yaw_of(r)
        pitch=math.degrees(math.asin(np.clip(-r[2,0],-1,1)))
        roll=math.degrees(math.atan2(-r[2,1],-r[2,2]))
        gap=sum(t.data.qpos[6:8])
        self.rect(0,0,WIDTH,BAR,INK)
        self.rect(VIEW,BAR,WIDTH-VIEW,HEIGHT-BAR,PANEL)
        self.text(24,33,'GripLab',26,TEXT,True,font=SANS)
        self.rect(146,16,78,35,'173d40',7)
        self.text(185,33,'UR5e',20,MINT,True,.5,MONO)
        self.text(247,33,'MuJoCo   /   旋转入位',16,DIM,True)
        self.dot(709,34,4,MINT)
        self.text(725,34,'操作示范' if demo else ('%.0f FPS'%fps if fps else '本地仿真'),16,DIM,True)
        for key,(x,y,w,h,label) in BUTTONS.items():
            self.rect(x,y,w,h,'395669' if hit(*mouse)==key else '243545',7)
            self.text(x+(w-27)/2,y+h/2,label,15,TEXT,True,.5)
            keycap(self,x+w-34,y+h/2,key.upper())

        self.text(972,94,'手腕相机',20,TEXT,True)
        self.text(1260,94,f'高度 {tip.xpos[2]*1000:.0f} mm',16,DIM,False,1)
        x,y,w,h=WRIST
        self.rect(x-2,y-2,w+4,h+4,LINE,3)
        self.text(972,362,f'工件 {judge.angle:+.0f}°',17,ORANGE,True)
        self.text(1260,362,f'目标 {judge.scene.goal[2]:+.0f}°',17,MINT,True,1)
        self.line([(972,387),(1260,387)],LINE)
        # These are keyboard legends, never clickable robot commands.
        for y,keys,label,value in [
                (418,'wasd','平移',''),
                (462,'qe','下降 / 升高','5 mm'),
                (511,'zx','偏航',f'{yaw:+.1f}°'),
                (555,'ki','俯仰',f'{round(pitch):+d}°'),
                (599,'jl','横滚',f'{round(roll):+d}°'),
                (643,'c','恢复水平',''),
                (690,' ','松开' if ctrl.closed else '夹紧',f'{gap*1000:.0f} mm')]:
            self.text(972,y,label,16,TEXT,True)
            if value:
                self.text(1175,y,value,16,MINT,True,1)
            left=1260-(51 if keys==' ' else 32*len(keys)-6)
            for i,k in enumerate(keys):
                keycap(self,left+32*i,y,'空格' if k==' ' else k.upper(),k in ctrl.keys)
        self.line([(972,718),(1260,718)],LINE)
        if ctrl.blocked:
            line1,line2='已到达运动极限','降低倾角或回到工作区中心'
        elif judge.done:
            line1,line2='任务完成  ·  可继续操作','按 N 换一局，按 R 重置'
        else:
            line1='WASD 平移 10 mm  ·  Q/E 升降 5 mm'
            line2='长按连续移动  ·  Shift 微调 1 mm'
        self.text(1116,747,line1,15,ORANGE if ctrl.blocked else MINT if judge.done else DIM,judge.done,.5)
        self.text(1116,775,line2,15,DIM,False,.5)
        self.image.flush()


class View:
    def __init__(self,t,headless=False,fast=False,appearance=0,native=False):
        self.t=t
        self.headless=headless
        m=t.model
        self.ctx=None
        if headless:
            self.ctx=mj.GLContext(WIDTH,HEIGHT)
            self.ctx.make_current()
        self.cam=mj.MjvCamera()
        self.cam.azimuth=99
        self.cam.lookat[:]=0,.09,.228
        self.cam.distance=1.49
        self.cam.elevation=-49
        self.wrist=mj.MjvCamera()
        self.wrist.type=mj.mjtCamera.mjCAMERA_FIXED
        self.wrist.fixedcamid=m.camera('wrist').id
        x,y,w,h=WRIST
        self.inset=mj.MjrRect(x,HEIGHT-y-h,w,h)
        self.opts=mj.MjvOption()
        self.opts.geomgroup[3]=0
        if fast:
            m.vis.quality.offsamples=0
        self.studio=None
        if not native:
            try:
                from .studio import Studio
                self.studio=Studio(t,fast,appearance,self.inset)
            except (ImportError, FileNotFoundError) as exc:
                warnings.warn(f'Using native MuJoCo renderer: {exc}')
        if self.studio is None:
            self.con=mj.MjrContext(m,mj.mjtFontScale.mjFONTSCALE_150)
        self.scene=mj.MjvScene(m,maxgeom=300)
        self.wrist_scene=mj.MjvScene(m,maxgeom=300)
        if fast:
            for scene in (self.scene,self.wrist_scene):
                scene.flags[mj.mjtRndFlag.mjRND_SHADOW]=False
        self.panel=Panel()
        self.mouse=(-1,-1)
        self.frame=mj.MjrRect(0,0,WIDTH,HEIGHT)
        self.view=mj.MjrRect(0,0,VIEW,HEIGHT-BAR)

    def render(self,fps=None,demo=False):
        m,d=self.t.model,self.t.data
        mj.mjv_updateScene(m,d,self.opts,None,self.cam,mj.mjtCatBit.mjCAT_ALL,self.scene)
        self.panel.draw(self.t,fps,self.mouse,demo)
        if self.studio:
            mj.mjv_updateCamera(m,d,self.wrist,self.wrist_scene)
            return self.studio.render(self.scene,self.wrist_scene,self.panel)
        mj.mjr_setBuffer(mj.mjtFramebuffer.mjFB_OFFSCREEN,self.con)
        mj.mjr_render(self.view,self.scene,self.con)
        for x,y,w,h in [(0,0,WIDTH,BAR),(VIEW,BAR,WIDTH-VIEW,HEIGHT-BAR)]:
            data=np.ascontiguousarray(self.panel.arr[y:y+h,x:x+w][::-1,:,2::-1])
            mj.mjr_drawPixels(data.ravel(),None,mj.MjrRect(x,HEIGHT-y-h,w,h),self.con)

        mj.mjv_updateScene(m,d,self.opts,None,self.wrist,mj.mjtCatBit.mjCAT_ALL,self.wrist_scene)
        mj.mjr_render(self.inset,self.wrist_scene,self.con)

    def finish(self):
        if self.studio:
            self.studio.c.finish()
        else:
            mj.mjr_finish()

    def pixels(self):
        if self.studio:
            return self.studio.pixels()
        pix=np.empty((HEIGHT,WIDTH,3),np.uint8)
        mj.mjr_readPixels(pix,None,self.frame,self.con)
        return np.ascontiguousarray(pix[::-1])

    def present(self,w,h):
        if not w or not h:
            return
        if self.studio:
            return self.studio.present(w,h)
        x,y,s=viewport(w,h)
        dst=mj.MjrRect(round(x),round(y),round(WIDTH*s),round(HEIGHT*s))
        mj.mjr_setBuffer(mj.mjtFramebuffer.mjFB_WINDOW,self.con)
        mj.mjr_rectangle(mj.MjrRect(0,0,w,h),.03,.05,.07,1.)
        mj.mjr_setBuffer(mj.mjtFramebuffer.mjFB_OFFSCREEN,self.con)
        mj.mjr_blitBuffer(self.frame,dst,1,0,self.con)

    def close(self):
        if self.studio:
            self.studio.close()
        else:
            self.con.free()
        if self.ctx:
            self.ctx.free()
