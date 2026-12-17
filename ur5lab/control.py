"""UR5e Cartesian controller. SI units, world Z up, tool Z down at home.
This module runs without either engine. Angles sent to drives are in radians.
"""
import math
from dataclasses import dataclass
import numpy as np

BASE = np.array([0., .455, 0.])
# Offsets in the robosuite link frames. Preserve forearm/upper-arm lateral offsets.
OFFSETS = np.array([(0,0,.1625), (0,.138,0), (0,-.131,.425),
                    (0,0,.3922), (0,.1263,0), (0,0,.0997)])
AXES = (2,1,1,1,2,1)
TCP = .0996 + .141
OPEN, CLOSE = .047, .006
DT = 1 / 240
HOME = np.array([0., -.055, .163, 0., 0., 0.])
BLOCK = np.array([.120, .042, .050])
LIMITS = np.array([[-.265, .265], [-.135,.145], [.025,.25],
                   [-180,180], [-40,40], [-40,40]])
# Per-axis rates while held, in m/s for XYZ and degrees/s for rotations.
HOLD_SPEED = (.115,.115,.080,55.,55.,55.)
FINE_SPEED = (.025,.025,.015)
COMMANDS = {
    'a': (0,-.01), 'd': (0,.01), 'w': (1,.01), 's': (1,-.01),
    'q': (2,-.005), 'e': (2,.005), 'z': (3,-15.), 'x': (3,15.),
    'i': (4,5.), 'k': (4,-5.), 'j': (5,-5.), 'l': (5,5.),
}
ARM_GAINS = [(2800,150,150),(3500,180,150),(2600,108,150),
             (700,26,28),(540,19,28),(380,13,28)]


def rot(axis, theta):
    s, c = math.sin(theta), math.cos(theta)
    i, j = (axis+1)%3, (axis+2)%3
    r = np.eye(3)
    r[i,i] = r[j,j] = c
    r[i,j], r[j,i] = -s, s
    return r


PRE = [rot(1,np.pi/2) if i in (1,3) else np.eye(3) for i in range(6)]
DOWN = rot(0,math.pi)


def desired(p):
    yaw, pitch, roll = np.radians(p[3:])
    return rot(2,yaw) @ rot(1,pitch) @ rot(0,roll) @ DOWN


def fk(q, jacobian=False):
    p, r = BASE.copy(), np.eye(3)
    axes, origins = [], []
    for offset, pre, axis, angle in zip(OFFSETS, PRE, AXES, q):
        p = p + r @ offset
        r = r @ pre
        if jacobian:
            axes.append(r[:,axis])
            origins.append(p)
        r = r @ rot(axis,angle)
    p = p + r[:,1]*TCP
    frame = r @ rot(0,-np.pi/2)
    if jacobian:
        return p, frame, np.vstack((np.cross(axes,p-origins).T,np.array(axes).T))
    return p, frame


def solve(pose, previous=None):
    """Damped SE(3) inverse kinematics. Remain on the previous elbow branch."""
    q = (np.array([-1.85, -1.4, 1.65, -1.82, -1.57, 0.])
         if previous is None else previous.copy())
    want = desired(pose)
    for _ in range(60 if previous is None else 10):
        p, r, jac = fk(q, True)
        dr = want @ r.T
        w = .5*np.array([dr[2,1]-dr[1,2],dr[0,2]-dr[2,0],dr[1,0]-dr[0,1]])
        angle = math.atan2(np.linalg.norm(w),(np.trace(dr)-1)/2)
        if angle > 1e-6:
            w *= angle/max(math.sin(angle),1e-8)
        diff = pose[:3] - p
        if diff@diff < 1e-12 and angle < 1e-5:
            return q
        error = np.concatenate((diff,w))
        dq = np.linalg.solve(jac.T@jac + 1.e-5*np.eye(6), jac.T@error)
        q += dq / max(1.,np.max(abs(dq))/.28)
        if abs(q[2]) >= np.pi or np.max(abs(q)) > 2*np.pi:
            return None
    return None


@dataclass(frozen=True)
class Layout:
    pickup: tuple = (-.16, .015, 30.)
    goal: tuple = (.16, -.055, -45.)


def layout(seed):
    if not seed:
        return Layout()
    rng = np.random.default_rng(seed)
    side = rng.choice([-1,1])
    def point(a, yaw):
        return (a*rng.integers(12,20)/100, rng.integers(-8,8)/100, float(yaw))
    angle = rng.choice([15,30,45,60])
    return Layout(point(-side,angle),point(side,angle-90))


class Controller:
    def __init__(self):
        self.target = HOME.copy()
        self.pose = HOME.copy()
        self.q = solve(self.pose)
        if self.q is None:
            raise RuntimeError('No UR5e home solution')
        self.closed = self.blocked = False
        self.gap = OPEN
        self.keys = {}
        self.actions = 0

    def key(self, k, down=True, fine=False):
        if not down:
            self.keys.pop(k,None)
            return
        if k in self.keys:
            return
        self.actions += 1
        if k == 'space':
            self.closed = not self.closed
        elif k == 'c':
            self.target[4:] = 0
        elif k in COMMANDS:
            a, step = COMMANDS[k]
            fine = fine and a < 3
            self.keys[k] = (0.,fine)
            self.target[a] += math.copysign(.001,step) if fine else step
        self.limit()

    def limit(self):
        self.target = np.clip(self.target,*LIMITS.T)
        # Lowest finger corner must stay above the mat even when tilted.
        local_z = desired(self.target)[2]
        z = abs(local_z) @ np.array([.019, .060, .020]) + .003
        self.target[2] = max(self.target[2], z)

    def step(self,dt):
        for key,(elapsed,fine) in self.keys.items():
            elapsed += dt
            self.keys[key] = (elapsed,fine)
            axis, step = COMMANDS[key]
            if elapsed > .26:
                speed = FINE_SPEED[axis] if fine else HOLD_SPEED[axis]
                self.target[axis] += dt*math.copysign(speed,step)
        self.limit()
        # Smooth interpolation in tool space, never teleport a rigid body.
        delta = self.target - self.pose
        delta[:3] *= min(1.,dt*.235/max(1e-10,np.linalg.norm(delta[:3])))
        delta[3:] = np.clip(delta[3:],-75*dt,75*dt)
        proposal = self.pose + delta
        if np.any(delta):
            q = solve(proposal,self.q)
            if q is None or np.max(abs(q-self.q)) > 3.14*dt:
                self.target = self.pose.copy()
                self.blocked = True
            else:
                self.q, self.pose = q, proposal
                self.blocked = False
        self.gap += np.clip((CLOSE if self.closed else OPEN)-self.gap, -.100*dt,.100*dt)
        return np.r_[self.q,self.gap,self.gap]


def yaw_of(r):
    return math.degrees(math.atan2(r[1,0],r[0,0]))


class Judge:
    """Only observed physical states contribute to the score."""
    def __init__(self,scene):
        self.scene = scene
        self.lifted = self.done = self.released_low = False
        self.stable = self.elapsed = 0.
        self.error = 180.
        self.xyz = np.zeros(3)
        self.angle = 0.
        self.last = None
        self.was_closed = False

    def update(self,position,rotation,closed,actual_gap,dt):
        self.elapsed += dt
        self.xyz = np.array(position,copy=True)
        self.angle = yaw_of(rotation)
        x,y,a = self.scene.goal
        self.error = abs((self.angle-a+90)%180-90)
        # Keep the first success while continuing to report the live workpiece.
        if self.done:
            return
        if closed and actual_gap > .022 and position[2] > .085:
            self.lifted = True
        if closed:
            self.released_low = False
        elif self.was_closed:
            self.released_low = self.lifted and position[2] < .046
        self.was_closed = closed
        r = rot(2,math.radians(-a))
        offset = r @ (position-np.array([x,y,.025]))
        half = abs(r@rotation) @ (BLOCK/2)
        inside = np.all(abs(offset[:2])+half[:2] <= [.077,.037])
        settled = (self.last is not None and np.linalg.norm(position-self.last)<dt*.009)
        self.last = self.xyz.copy()
        valid = (inside and self.released_low and actual_gap>.07 and self.error<=7.5
                 and rotation[2,2]>.995 and abs(offset[2])<.003 and settled)
        self.stable = self.stable + dt if valid else 0.
        self.done = self.stable >= .45
