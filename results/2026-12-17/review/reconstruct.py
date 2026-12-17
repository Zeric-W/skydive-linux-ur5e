"""Offline reconstruction of this run. Run with Python 3.10 and MuJoCo 3.11.0.
The input stream below was inferred from the saved targets, not recorded directly.
--video also renders a new simulation video up to the last sample (no screen capture).
"""
import os
os.environ['MUJOCO_GL']='egl'
from pathlib import Path
import hashlib
import json
import sys
import subprocess
import math
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]))
from ur5lab.plant import Plant
from ur5lab.control import rot, BLOCK, DT
from ur5lab.replay import issue

source=HERE.parent/'task.jsonl'
raw=source.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='9ecfee01d01f644759a2d73d351c0f4c4796c22856f86a55bce661aa691ccd01'
rows=[json.loads(line) for line in raw.splitlines()]
samples={round(r['sim_time_s']/DT):r for r in rows}
commands=[r for r in rows if r['event']=='command']
keys='xx'+'a'*6+'w'+'a'*4+'w'*4+'a'*11+'qqddqq e'+'z'*5+'ddsssdd'+'q'*5+' e'
# The target increments identify the keys, and the extra travel identifies
# the number of held steps. Per press, fit how many of the 0..24 steps from
# the desktop frame occurred after the press, matching measured joint gaps,
# workpiece position and yaw. Short key release times are not identifiable.
offsets=[6, 5, 5, 5, 5, 5, 6, 5, 5, 5, 5, 5, 6, 5, 6, 5, 6, 5, 6, 5, 5, 5, 6, 6, 6, 6, 6, 5, 7, 5, 5, 5, 6, 5, 5, 5, 5, 5, 5, 6, 5, 6, 5, 6, 5, 5, 5, 6, 5, 6, 5, 5, 6, 5, 4]
held={29:247,30:227,36:290,42:361,43:314,49:234}
assert len(commands)==len(offsets)==len(keys)==55
starts={}
ends={}
for i,(key,c,k) in enumerate(zip(keys,commands,offsets),1):
    tick=round(c['sim_time_s']/DT)-k
    starts[tick]=key if key!=' ' else 'space'
    ends[tick+held.get(i,k)]=starts[tick]
    if i==48:
        adjustment=tick+90

def snapshot(t, tick):
    j=t.judge
    x,y,a=j.scene.goal
    world_to_goal=rot(2,-math.radians(a))
    center=world_to_goal@(j.xyz-[x,y,.025])*1000
    R=t.data.body('part').xmat.reshape(3,3)
    axes=world_to_goal@R
    half=abs(axes)@(BLOCK*500)
    clearance=[77.,37.]-abs(center[:2])-half[:2]
    corners=[[*(center+axes@np.array([u,v,w]))[:2]] for u in (-60,60) for v in (-21,21) for w in (-25,25)]
    return dict(t=tick*DT,center_mm=center.tolist(),rotation=axes.tolist(),
                half_mm=half.tolist(),clearance_mm=clearance.tolist(),corners=corners,
                released_low=bool(j.released_low),opening_mm=sum(t.data.qpos[6:8])*1000,
                up=float(R[2,2]),angle_error_deg=j.error,inside=bool(min(clearance)>=0.),
                success=bool(j.done))

def simulate(extra='',video=False):
    t=Plant()
    j=t.judge
    if video:
        from ur5lab.view import View,Panel,INK,MINT
        class Review(Panel):
            def draw(self,*args):
                super().draw(*args)
                self.rect(698,10,198,48,INK)
                self.text(710,34,f'日志重建   {j.elapsed:05.2f} s',16,MINT,True)
                self.image.flush()
        v=View(t,headless=True)
        v.panel=Review()
        proc=subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24',
            '-s','1280x800','-r','24','-i','-','-an','-c:v','libx264','-preset','fast','-threads','4',
            '-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',str(HERE/'reconstruction.mp4')],
            stdin=subprocess.PIPE)
    matched=0
    maxstable=stable=0
    released=[]
    last_tick=max(samples)
    previous=None
    for tick in range(last_tick+1):
        if tick in samples and not extra:
            r=samples[tick]
            assert r['actions']==t.ctrl.actions and r['close']==t.ctrl.closed
            assert r['part_m']==j.xyz.tolist() and r['yaw_deg']==j.angle
            assert r['xyz_m_ypr_deg']==t.ctrl.target.tolist()
            assert r['measured_gap_m']==sum(t.data.qpos[6:8])
            assert r['angle_error_deg']==j.error
            matched+=1
        if tick in ends:
            t.ctrl.key(ends[tick],False)
        if video and (tick%10==0 or tick==last_tick):
            v.render()
            proc.stdin.write(v.pixels().tobytes())
        if j.released_low:
            state=snapshot(t,tick)
            other=(j.lifted and state['opening_mm']>70 and j.error<=7.5 and state['up']>.995
                   and abs(j.xyz[2]-.025)<.003 and np.linalg.norm(j.xyz-previous)<DT*.009)
            state['other_ok']=bool(other)
            stable=stable+1 if other else 0
            maxstable=max(stable,maxstable)
            released.append(state)
        if tick==last_tick:
            break
        if tick in starts:
            t.ctrl.key(starts[tick])
        if tick==adjustment and extra:
            issue(t.ctrl,extra)
        previous=j.xyz.copy()
        t.step()
    if video:
        proc.stdin.close()
        assert proc.wait()==0
        v.close()
    assert extra or matched==len(rows)
    valid=[r for r in released if r['other_ok']]
    summary=dict(added_taps=extra, matched_samples=matched,release_samples=len(released),
        other_ok_samples=len(valid),max_other_ok_s=maxstable*DT,
        best_short_clearance_mm=max(r['clearance_mm'][1] for r in valid),
        inside_and_other_count=sum(r['inside'] for r in valid),
        first_release=released[0],last=released[-1])
    return summary

if __name__=='__main__':
    items=[simulate(video='--video' in sys.argv),simulate('D'),simulate('DW')]
    expected=json.loads((HERE/'check.json').read_text())
    if items != expected:
        raise RuntimeError('Reconstruction differs from the archived check.json. Check MuJoCo, NumPy and model versions.')
    print('case   matched   stable_s   best_short_mm   final_clearance_mm   success')
    for item in items:
        matched=item['matched_samples'] if not item['added_taps'] else 'n/a'
        print(item['added_taps'] or 'original',matched,item['max_other_ok_s'],
              item['best_short_clearance_mm'],item['last']['clearance_mm'],item['last']['success'])
