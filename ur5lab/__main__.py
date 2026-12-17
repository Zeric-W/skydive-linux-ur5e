from pathlib import Path
import argparse
import json
import os
import time
import subprocess
import numpy as np
from .control import DT, COMMANDS
from .replay import commands,issue
from .trace import Trace
from griplab.controls import logical,WIDTH,HEIGHT


def bind_input(win,plant,view,hit,fullscreen):
    """Only keyboard events may command the arm. Both camera feeds are passive."""
    import glfw as gl
    def command(key,down,fine=False):
        if key=='f' and down:
            fullscreen()
        elif key in ('r','n') and down:
            plant.reset(plant.seed+int(key=='n'))
        else:
            plant.ctrl.key(key,down,fine)
    keys={getattr(gl,'KEY_'+k.upper()):k for k in [*COMMANDS,'space','f','r','n','c']}
    def key_cb(_,code,scan,action,mods):
        if action==gl.REPEAT:
            return
        if code==gl.KEY_ESCAPE and action==gl.PRESS:
            fullscreen(exit_only=True)
        if code in keys:
            command(keys[code],action==gl.PRESS,bool(mods & gl.MOD_SHIFT))
    def move(_,u,v):
        view.mouse=logical(u,v,*[max(1,m) for m in gl.get_window_size(win)])
    def click(_,button,action,mods):
        move(win,*gl.get_cursor_pos(win))
        if button==gl.MOUSE_BUTTON_LEFT and action==gl.PRESS:
            k=hit(*view.mouse)
            if k:
                command(k,True)
    gl.set_key_callback(win,key_cb)
    gl.set_mouse_button_callback(win,click)
    gl.set_cursor_pos_callback(win,move)
    gl.set_window_focus_callback(win,lambda _,focused: None if focused else plant.ctrl.keys.clear())


def desktop(args, plant, View, hit):
    import glfw as gl
    trace=Trace(args.log,'MuJoCo')
    if not gl.init():
        raise SystemExit('没有可用的桌面，请从图形桌面的终端运行 ./run.sh')
    try:
        monitor=gl.get_primary_monitor()
        x,y,w,h=gl.get_monitor_workarea(monitor)
        scale=min(1.,(w-20)/WIDTH,(h-70)/HEIGHT)
        ww,hh=round(WIDTH*scale),round(HEIGHT*scale)
        win=gl.create_window(ww,hh,'GripLab | UR5e · MuJoCo',None,None)
        if not win:
            raise SystemExit('GLFW window creation failed')
        gl.set_window_pos(win,x+(w-ww)//2,y+(h-hh)//2)
        gl.make_context_current(win)
        gl.swap_interval(1)
        view=View(plant,fast=args.fast,appearance=args.appearance,native=args.native)
        saved=None
        def fullscreen(exit_only=False):
            nonlocal saved
            if saved:
                gl.set_window_monitor(win,None,*saved,0)
                saved=None
            elif not exit_only:
                saved=(*gl.get_window_pos(win),*gl.get_window_size(win))
                mode=gl.get_video_mode(monitor)
                gl.set_window_monitor(win,monitor,0,0,*mode.size,mode.refresh_rate)
        bind_input(win,plant,view,hit,fullscreen)
        if args.fullscreen:
            fullscreen()
        last=start=time.perf_counter()
        acc=frames=0
        fps=None
        try:
            while not gl.window_should_close(win):
                gl.poll_events()
                now=time.perf_counter()
                if gl.get_window_attrib(win,gl.ICONIFIED):
                    gl.wait_events_timeout(.15)
                    last=start=time.perf_counter()
                    frames=0
                    continue
                acc+=min(.1,now-last)
                last=now
                steps=int(acc/DT)
                plant.step(steps)
                acc-=steps*DT
                trace.sample(plant.ctrl,plant.judge,sum(plant.data.qpos[6:8]))
                view.render(fps)
                view.present(*gl.get_framebuffer_size(win))
                gl.swap_buffers(win)
                frames+=1
                if now-start>=.8:
                    fps=frames/(now-start)
                    start,frames=now,0
                rest=1/60-(time.perf_counter()-now)
                if rest>.001:
                    time.sleep(rest-.0007)
        finally:
            view.close()
    finally:
        gl.terminate()


def offline(args,t,View):
    from .plant import mj
    trace=Trace(args.log,'MuJoCo demo')
    view=View(t,headless=True,fast=args.fast,appearance=args.appearance,native=args.native)
    try:
        if args.snapshot:
            from PIL import Image
            t.step(48)
            view.render()
            Image.fromarray(view.pixels()).save(args.snapshot)
            return
        if args.benchmark:
            samples=[]
            moves={0:'a'*16+'w'*7,65:'d'*32,130:'a'*32}
            for i in range(140):
                if i in moves:
                    issue(t.ctrl,moves[i])
                start=time.perf_counter()
                t.step(4)
                view.render()
                view.finish()
                if i>=15:
                    samples.append(time.perf_counter()-start)
            print(json.dumps(dict(engine='MuJoCo '+mj.__version__,pixels=[WIDTH,HEIGHT],
                      renderer='studio' if view.studio else 'native',mode='fast' if args.fast else 'quality',frames=len(samples),
                      mean_fps=round(1/np.mean(samples),1),
                      p95_ms=round(np.percentile(samples,95)*1000,2)),indent=2))
            return
        seq=commands(t.judge.scene)
        encoder=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24',
                 '-s','1280x800','-r','30','-i','-','-an','-c:v','libx264','-preset','fast',
                 '-pix_fmt','yuv420p','-crf','17','-movflags','+faststart',str(args.demo_video)]
        with subprocess.Popen(encoder,stdin=subprocess.PIPE) as process:
            for i in range(390):
                while seq and i/30>=seq[0][0]:
                    issue(t.ctrl,seq.pop(0)[1])
                t.step(8)
                trace.sample(t.ctrl,t.judge,sum(t.data.qpos[6:8]))
                view.render(demo=True)
                process.stdin.write(view.pixels().tobytes())
            process.stdin.close()
            if process.wait()!=0 or not t.judge.done:
                raise RuntimeError('Video encode or physical placement failed')
        print('MuJoCo success, yaw error %.2f degrees'%t.judge.error)
    finally:
        view.close()


def main():
    parser=argparse.ArgumentParser(description='GripLab | UR5e / MuJoCo')
    parser.add_argument('--seed',type=int,default=0)
    parser.add_argument('--log',type=Path,help='append task events to a JSONL file')
    parser.add_argument('--fullscreen',action='store_true')
    parser.add_argument('--native',action='store_true',help='use original MuJoCo renderer')
    parser.add_argument('--appearance',type=int,default=0,help='repeatable material and lighting seed')
    parser.add_argument('--fast',action='store_true',help='reduce rendering cost')

    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--snapshot',type=Path)
    modes.add_argument('--demo-video',type=Path)
    modes.add_argument('--benchmark',action='store_true')
    args=parser.parse_args()
    if min(args.seed,args.appearance)<0:
        parser.error('seed and appearance must be nonnegative')
    headless=bool(args.snapshot or args.demo_video or args.benchmark)
    if headless:
        os.environ['MUJOCO_GL']='egl'
    from .view import View,hit
    from .plant import Plant
    t=Plant(args.seed)
    if headless:
        offline(args,t,View)
    else:
        desktop(args,t,View,hit)


if __name__=='__main__':
    main()
