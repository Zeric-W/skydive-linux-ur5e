"""Optional local event log for offline evaluation. No desktop or key logging."""
import json
import time
from pathlib import Path


class Trace:
    def __init__(self,path,engine):
        self.path=Path(path) if path else None
        self.engine=engine
        self.last=None
        self.uid=None
        self.actions=0

    def sample(self,ctrl,judge,aperture):
        if not self.path:
            return
        if self.last is not judge:
            self.last=judge
            self.uid=time.time_ns()
            self.actions=-1
            self.lifted=self.done=False
        if self.actions==ctrl.actions and self.lifted==judge.lifted and self.done==judge.done:
            return
        event=('success' if judge.done and not self.done else 'lift' if judge.lifted!=self.lifted
               else 'start' if self.actions<0 else 'command')
        self.actions,self.lifted,self.done=ctrl.actions,judge.lifted,judge.done
        data=dict(session=self.uid,engine=self.engine,event=event,sim_time_s=round(judge.elapsed,4),
                  actions=ctrl.actions,xyz_m_ypr_deg=ctrl.target.tolist(),close=ctrl.closed,
                  measured_gap_m=float(aperture),part_m=judge.xyz.tolist(),
                  yaw_deg=judge.angle,goal=judge.scene.goal,angle_error_deg=judge.error)
        with self.path.open('a',encoding='utf-8') as stream:
            print(json.dumps(data),file=stream)
