"""Build the shared rigid-body scene from robosuite's local UR5e meshes."""
from pathlib import Path
import sys
import os
import xml.etree.ElementTree as ET
import numpy as np
from .control import (BASE, OFFSETS, BLOCK, ARM_GAINS, DT, OPEN, Controller,
                      Judge, layout, rot)

import mujoco as mj


def assets():
    for path in ([Path(os.environ['UR5E_ASSETS'])] if os.environ.get('UR5E_ASSETS') else
                 [Path(p)/'robosuite/models/assets/robots/ur5e' for p in sys.path]):
        if (path/'robot.xml').is_file():
            return path.resolve()
    raise FileNotFoundError('Set UR5E_ASSETS to the robosuite 1.4 UR5e directory with robot.xml.')


def vec(v):
    return ' '.join(map(str,v))


def geom(parent, name, pos, half, color, physical=False, shape='box', **attrs):
    return ET.SubElement(parent,'geom',name=name,type=shape,pos=vec(pos),
                         size=vec(half),rgba=vec((*color,1)),contype=str(int(physical)),
                         conaffinity=str(int(physical)),**attrs)


def xml(scene,visual=True):
    directory = assets()
    tree = ET.parse(directory/'robot.xml')
    root = tree.getroot()
    ET.SubElement(root,'compiler',angle='radian',meshdir=str(directory),autolimits='true')
    ET.SubElement(root,'option',timestep=str(DT),integrator='implicitfast',
                  solver='Newton',iterations='60',cone='elliptic',impratio='10')
    ET.SubElement(root,"statistic",center="0 .13 .2",extent="1.35")
    graphics = ET.SubElement(root,'visual')
    ET.SubElement(graphics,'global',offwidth='1280',offheight='800')
    ET.SubElement(graphics,'quality',offsamples='2',shadowsize='1536')
    ET.SubElement(graphics,'headlight',ambient='.38 .4 .44',diffuse='.4 .38 .36',
                  specular='.12 .12 .12')
    ET.SubElement(graphics,'map',znear='.02',zfar='8')
    world = root.find('worldbody')
    root.remove(root.find('actuator'))
    motors = ET.SubElement(root,'actuator')
    ET.SubElement(ET.SubElement(root,"contact"),"exclude",body1="base",body2="shoulder_link")
    base = world.find('body')
    base.set('pos',vec(BASE))
    base.remove(base.find('camera'))
    bodies = base.findall('.//body')
    arm = bodies[:6]
    for i, (body,offset,(kp,kd,force)) in enumerate(zip(arm,OFFSETS,ARM_GAINS)):
        body.set('pos',vec(offset))
        body.set('gravcomp','1')
        joint = body.find('joint')
        joint.set('armature','.08' if i<3 else '.022')
        ET.SubElement(motors,'position',name='axis%d'%i,joint=joint.get('name'),kp=str(kp),
                      kv=str(kd),forcerange=vec((-force,force)))
    for body in [base]+arm:
        for g in body.findall('geom'):
            if g.get('contype') != '0':
                g.set('group','3')
                g.set('rgba','0 0 0 0')
            elif not visual:
                body.remove(g)
    if not visual:
        asset = root.find('asset')
        for m in asset.findall('mesh'):
            if m.get('file').endswith('.obj'):
                asset.remove(m)
    hand = bodies[6]
    hand.remove(hand.find('camera'))
    hand.set('pos','0 .0996 0')
    hand.set('gravcomp','1')
    dark,metal,teal = (.062,.085,.115),(.52,.59,.65),(.08,.78,.64)
    ET.SubElement(hand,'inertial',pos='0 0 .043',mass='.61',diaginertia='.0012 .0008 .0014')
    geom(hand,'adapter',(0,0,.012),(.038,.012),metal,True,'cylinder')
    geom(hand,'hub',(0,0,.030),(.034,.009),dark,True,'cylinder')
    geom(hand,'tool_led',(0,0,.033),(.0346,.002),teal,False,'cylinder')
    geom(hand,'housing',(0,0,.058),(.026,.063,.020),dark,True)
    geom(hand,'slide',(0,0,.080),(.019,.060,.004),metal)
    geom(hand,'heading',(0,0,.038),(.025,.004,.001),teal)
    ET.SubElement(hand,'site',name='tcp',pos='0 0 .141',size='.002',rgba='0 0 0 0')
    # Rigid, side-mounted eye in hand. MuJoCo looks along local -Z. Aim
    # between the two pads, with image right along tool X at zero tilt.
    tilt=np.deg2rad(34.)
    lens=np.array([-.080,0,.062])
    forward=np.array([np.sin(tilt),0,np.cos(tilt)])
    ET.SubElement(hand,'camera',name='wrist',mode='fixed',pos=vec(lens),fovy='76',
                  xyaxes=vec([np.cos(tilt),0,-np.sin(tilt),0,-1,0]))
    # Visual bracket only. The existing inertia and contacts stay unchanged.
    geom(hand,'camera_arm',(-.053,0,.049),(.028,.011,.003),metal)
    geom(hand,'camera_case',lens-.019*forward,(.015,.019,.012),dark,
         euler=vec([0,tilt,0]))
    geom(hand,'camera_ring',lens-.005*forward,(.010,.003),metal,False,'cylinder',
         euler=vec([0,tilt,0]))
    geom(hand,'camera_lens',lens-.002*forward,(.007,.002),(.028,.065,.107),False,'cylinder',
         euler=vec([0,tilt,0]))
    for sign,suffix in [(-1,'a'),(1,'b')]:
        finger = ET.SubElement(hand,'body',name='finger_'+suffix,gravcomp='1')
        ET.SubElement(finger,'inertial',pos=vec([0,sign*.007,.123]),mass='.075',
                      diaginertia='.000053 .000058 .000017')
        ET.SubElement(finger,'joint',name='jaw_'+suffix,type='slide',axis=vec([0,sign,0]),
                      range='.005 .048',armature='.03',damping='1')
        geom(finger,'finger_mount_'+suffix,(0,sign*.007,.092),(.016,.007,.008),metal,True)
        geom(finger,'finger_shaft_'+suffix,(0,sign*.008,.129),(.014,.005,.03),dark,True)
        geom(finger,'pad_'+suffix,(0,sign*.002,.141),(.018,.002,.019),(.18,.21,.24),True,
             friction='1.6 .003 .0001',solref='.007 1',solimp='.95 .995 .001',condim='4')
        ET.SubElement(motors,'position',name='gripper_'+suffix,joint='jaw_'+suffix,
                      kp='2100',kv='22',forcerange='-22 22')
    # Flat work surface. Target guides are visual only, with no collision barriers.
    geom(world,"studio_floor",(0,0,-.29),(3.5,3.5,.04),(.12,.151,.18))
    geom(world,"pedestal",(0,.12,-.155),(.49,.43,.092),(.145,.182,.21))
    geom(world,"lip",(0,.12,-.071),(.51,.45,.006),(.05,.095,.12))
    geom(world,'table',(0,.12,-.026),(.534,.466,.026),(.224,.277,.328),True,friction='1 .003 .0001')
    geom(world,'edge',(0,.12,-.059),(.538,.470,.007),metal)
    geom(world,'baseplate',(0,.455,-.001),(.106,.102,.002),dark)
    for i in range(-4,5):
        geom(world,'rule_x%d'%(i+4),(i*.1,.002,.00008),(.00036,.27,.00004),(.31,.37,.43))
    for i in range(-2,3):
        geom(world,'rule_y%d'%(i+2),(0,i*.1,.00008),(.45,.00036,.00004),(.31,.37,.43))
    for i,x in enumerate([-.48,.48]):
        geom(world,'rail%d'%i,(x,.12,.002),(.012,.463,.003),metal)
        for j,y in enumerate(np.linspace(-.30,.54,9)):
            geom(world,'bolt%d%d'%(i,j),(x,y,.005),(.006,.001),dark,False,'cylinder')
    gx,gy,angle = scene.goal
    yaw = np.radians(angle)
    for i,(x,y,hx,hy) in enumerate([(0,0,.077,.037),(.077,0,.002,.039),(-.077,0,.002,.039),
                                    (0,.037,.077,.002),(0,-.037,.077,.002),(0,0,.058,.001)]):
        p = rot(2,yaw) @ np.array([x,y,0]) + [gx,gy,.00024 if i==0 else .00043]
        geom(world,'goal%d'%i,p,(hx,hy,.00007),teal if i else (.045,.275,.247),
             euler=vec([0,0,yaw]))
    x,y,a = scene.pickup
    part = ET.SubElement(world,'body',name='part',pos=vec([x,y,.0254]),
                         euler=vec([0,0,np.radians(a)]))
    ET.SubElement(part,'freejoint',name='object_free')
    ET.SubElement(part,'inertial',mass='.104',pos='0 0 0',
                  diaginertia=vec(.104/12*(np.sum(BLOCK**2)-BLOCK**2)))
    geom(part,'workpiece',(0,0,0),BLOCK/2,(1.,.315,.055),True,condim='4',
         friction='1.15 .003 .0001',solref='.007 1',solimp='.95 .995 .001')
    geom(part,'stripe',(0,0,.0251),(.031,.002,.00015),(1.,.93,.70))
    for i,x in enumerate([-.044,.044]):
        geom(part,'washer%d'%i,(x,0,.0251),(.006,.00025),metal,False,'cylinder')
        geom(part,'hole%d'%i,(x,0,.0254),(.0038,.00018),dark,False,'cylinder')
    ET.SubElement(world,'light',pos='-.5 -.5 1.6',dir='.35 .4 -1',directional='true',
                  diffuse='.61 .60 .57',specular='.31 .3 .27',castshadow='true')
    ET.SubElement(world,'light',pos='1 1 1',dir='-1 -.8 -.8',directional='true',
                  diffuse='.24 .27 .3',specular='.1 .1 .1',castshadow='false')
    return ET.tostring(root,encoding='unicode')


class Plant:
    def __init__(self, seed=0, visual=True):
        self.model = mj.MjModel.from_xml_string(xml(layout(seed),visual))
        self.data = mj.MjData(self.model)
        self.reset(seed)

    def reset(self,seed):
        self.seed = seed
        m,d = self.model,self.data
        self.ctrl = Controller()
        self.judge = Judge(layout(seed))
        mj.mj_resetData(m,d)
        d.qpos[:6] = self.ctrl.q
        d.qpos[6:8] = OPEN
        d.ctrl[:] = d.qpos[:8]
        x,y,angle = self.judge.scene.pickup
        d.qpos[8:11] = x,y,.0254
        a = np.radians(angle)/2
        d.qpos[11:15] = np.cos(a),0,0,np.sin(a)
        gx,gy,degs = self.judge.scene.goal
        r = rot(2,np.radians(degs))
        for i,(u,v) in enumerate([(0,0),(.077,0),(-.077,0),(0,.037),(0,-.037),(0,0)]):
            g = m.geom('goal%d'%i)
            g.pos[:2] = (r @ [u,v,0])[:2]+[gx,gy]
            g.quat[:] = np.cos(np.radians(degs)/2),0,0,np.sin(np.radians(degs)/2)
        mj.mj_forward(m,d)
        self.judge.xyz = d.body("part").xpos.copy()
        self.judge.angle = angle

    def step(self,n=1):
        d = self.data
        for _ in range(n):
            d.ctrl[:] = self.ctrl.step(DT)
            mj.mj_step(self.model,d)
            part = d.body('part')
            self.judge.update(part.xpos,part.xmat.reshape(3,3),self.ctrl.closed,
                              d.qpos[6]+d.qpos[7],DT)
