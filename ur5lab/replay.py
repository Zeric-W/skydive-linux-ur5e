"""Timed keyboard demonstration. Uppercase letters denote Shift + key."""
from .control import COMMANDS, HOME, LIMITS


def commands(scene):
    x,y,a = scene.pickup
    u,v,b = scene.goal

    def taps(delta,positive,negative):
        key=positive if delta>0 else negative
        steps,fine=divmod(round(abs(delta)*1000),round(COMMANDS[positive][1]*1000))
        return key*steps+key.upper()*fine

    def move(dx,dy):
        return taps(dx,'d','a')+taps(dy,'w','s')

    def yaw(diff):
        return ('x' if diff>0 else 'z')*abs(round(diff/15))

    travel=HOME[2]-LIMITS[2,0]
    down=taps(-travel,'e','q')
    up=taps(travel,'e','q')
    return [(0.5,move(x-HOME[0],y-HOME[1])),(1.8,yaw(a)),(3.,down),(4.,' '),(4.85,up),
            (5.85,move(u-x,v-y)),(8.,yaw(b-a)),(9.65,down),(10.65,' '),
            (11.85,up)]  # Retract the empty gripper after the placement is scored.


def issue(ctrl,cmd):
    for key in cmd:
        k='space' if key==' ' else key.lower()
        ctrl.key(k,fine=key.isupper())
        ctrl.key(k,False)
