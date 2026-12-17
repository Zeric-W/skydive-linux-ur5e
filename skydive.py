#!/usr/bin/env python3
"""Run one GripLab trial in a private Xephyr display. Only --live starts Freefall."""
import argparse
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from ur5lab import displays

ROOT = Path(__file__).resolve().parent
LIMIT = 120
PROMPT = (
    '只操作当前 GripLab 仿真，用键盘完成一轮抓放。看主画面和手腕相机，'
    '将橙色工件夹起，旋转至与绿色框同向，放入框内，松开并等它落稳。'
    'W 远 S 近 A 左 D 右，短按平移 10 mm。Q 降 E 升，短按 5 mm，长按连续，'
    'Shift 配合移动键可微调 1 mm。Z/X 偏航减/加 15 度，空格开合。'
    '先对准工件中心和长边，降到约 25 mm 夹紧，抬至 100 mm 以上再搬运，'
    '放置前降回约 25 mm。每步等机械臂停稳。禁止切换窗口、重置、换局或使用其他程序。'
    '看到任务完成就停下并结束会话。'
)


def run(args, **kw):
    return sp.run(args, check=True, text=True, stdout=sp.PIPE, **kw).stdout.strip()


@contextmanager
def managed(args, **kw):
    # Include the WebRTC helper in cleanup, even if the client has already exited.
    p = sp.Popen(args, start_new_session=True, **kw)
    try:
        yield p
    finally:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, sig)
            except ProcessLookupError:
                break
            try:
                p.wait(timeout=2)
            except sp.TimeoutExpired:
                continue
            if sig == signal.SIGTERM:
                time.sleep(.1)
        p.wait()


def wait_for(test, children, description, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if any(p.poll() is not None for p in children):
            raise RuntimeError(description + '期间进程提前退出')
        value = test()
        if value:
            return value
        time.sleep(.1)
    raise RuntimeError(description + '超时')


def nested_env(display, authority):
    env = os.environ.copy()
    for name in ('WAYLAND_DISPLAY','WAYLAND_SOCKET','SWAYSOCK','HYPRLAND_INSTANCE_SIGNATURE',
                 'NIRI_SOCKET','XDG_CURRENT_DESKTOP','XDG_SESSION_DESKTOP','DESKTOP_SESSION',
                 'DBUS_SESSION_BUS_ADDRESS','MUJOCO_GL'):
        env.pop(name, None)
    env.update(DISPLAY=display, XAUTHORITY=str(authority), XDG_SESSION_TYPE='x11',
               GDK_BACKEND='x11', QT_QPA_PLATFORM='xcb', LIBGL_ALWAYS_SOFTWARE='1')
    return env


def start_lab(stack, tmp, log):
    for binary in ('Xephyr','xdpyinfo','xauth','xdotool','xrandr'):
        if not shutil.which(binary):
            raise RuntimeError('缺少 ' + binary)
    if not os.environ.get('DISPLAY') or sp.run(['xdpyinfo'], stdout=sp.DEVNULL,
            stderr=sp.DEVNULL, timeout=5).returncode:
        raise RuntimeError('无法连接宿主 X11 桌面，请在已登录的 Linux 图形桌面运行')
    target = displays.current_screen()
    width, height, _, _ = target.placement()
    size = f'{width}x{height}'
    print(f'已选定鼠标所在显示器 {target.name}，独立仿真窗口 {size}。', flush=True)
    display = ':' + str(100 + secrets.randbelow(9900))
    if (display == os.environ['DISPLAY'].split('.')[0] or
            Path('/tmp/.X11-unix/X'+display[1:]).exists()):
        raise RuntimeError('临时显示号已被占用，请重试')
    auth = tmp/'Xauthority'
    auth.touch(mode=0o600)
    run(['xauth','-f',str(auth)], input=f'add {display} . {secrets.token_hex(16)}\n')
    env = nested_env(display,auth)
    token = 'GripLab-' + secrets.token_hex(6)
    server = stack.enter_context(managed(['Xephyr',display,'-auth',str(auth),'-nolisten','tcp',
                '-noreset','-no-host-grab','-screen',size,'-title',f'Skydive | {token}']))
    def ready():
        info = sp.run(['xdpyinfo'],env=env,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=3)
        return not info.returncode and b'XTEST' in info.stdout
    wait_for(ready,[server],'等待独立 X11 显示器与 XTEST')
    displays.check_nested(env,(width,height))
    # Move only this instance's empty host window, before any task content exists.
    def find_host():
        ids = sp.run(['xdotool','search','--onlyvisible','--name',token],
                     stdout=sp.PIPE,text=True,timeout=3).stdout.split()
        return ids[0] if len(ids)==1 else None
    host_window = wait_for(find_host,[server],'定位 Xephyr 窗口',5)
    displays.move_to_screen(target,host_window)
    wait_for(lambda: displays.on_screen(target,host_window),[server],'确认窗口完全位于所选屏幕',4)
    def guard():
        displays.guard(target,host_window)
        displays.check_nested(env,(width,height))
    guard()
    lab = stack.enter_context(managed([str(ROOT/'run.sh'),'--fast','--fullscreen',
                                        '--seed','0','--log',str(log)],env=env))
    def find_lab():
        if not log.exists() or not log.stat().st_size:
            return None
        windows = sp.run(['xdotool','search','--onlyvisible','--name','^GripLab.*UR5e'],
                         env=env,text=True,stdout=sp.PIPE,timeout=3).stdout.split()
        return windows[0] if len(windows)==1 else None
    window = wait_for(find_lab,[server,lab],'等待 GripLab 首帧',30)
    run(['xdotool','windowfocus','--sync',window],env=env,timeout=4)
    if run(['xdotool','getwindowfocus','-f'],env=env,timeout=3) != window:
        raise RuntimeError('GripLab 未获得焦点')
    guard()
    return env,[server,lab],guard


def events(path):
    if path.exists():
        with path.open() as src:
            for line in src:
                if line.endswith('\n'):
                    yield json.loads(line)


def observe(stream,result):
    # Retain only connection evidence, never raw client output or private traces.
    for raw in iter(lambda:stream.readline(8192),b''):
        if b'[SKYDIVE -> CLIENT] session.created:' in raw:
            result['connected'] = True
            print('Skydive 会话已建立。',flush=True)
        elif b'[SKYDIVE -> CLIENT] computer.commands:' in raw:
            result['batches'] += 1
        elif b'Skydive offer failed (HTTP ' in raw:
            code=raw.split(b'Skydive offer failed (HTTP ',1)[1][:3]
            if code.isdigit():
                result['http_status']=int(code)
        elif b'[COMMAND FAILED]' in raw:
            result['input_errors'] += 1
        elif b'[CONFIRM]' in raw:
            result['confirmation_requested'] = True


def score(result, rows):
    """Task success alone cannot establish a Skydive result."""
    result['actions']=sum(row['actions'] for i,row in enumerate(rows)
                          if i+1==len(rows) or rows[i+1]['session']!=row['session'])
    result['lifted']=any(row['event']=='lift' for row in rows)
    result['placed']=any(row['event']=='success' for row in rows)
    result['passed']=bool(result['placed'] and result['connected'] and result['batches']
                          and result['actions'] and len({r['session'] for r in rows})==1)
    if not result['passed']:
        if not result['connected']:
            result['error']='未确认 Skydive 会话建立，请检查网络、登录和账号权限'
        elif not result['batches']:
            result['error']='已连接，未观察到模型操作消息'
        elif not result['actions']:
            result['error']='已收到模型消息，GripLab 未收到操作'
        elif result['placed']:
            result['error']='检测到重置或换局，本次成绩无效'
        else:
            result['error']='仿真已收到操作，尚未完成放置'


def trial(tmp, log, env, children, image, result, guard):
    # Extract the verified bundle privately. No FUSE or global installation.
    sp.run([image,'--appimage-extract'],cwd=tmp,env=env,stdout=sp.DEVNULL,check=True,timeout=45)
    app = tmp/'squashfs-root'/'AppRun'
    config = tmp/'trial.toml'
    config.write_text('mic = false\nsystem_audio = false\nwake_word = false\n')
    opts = [str(app),'--mode','linux','--monitors','primary','--config',str(config),'--no-mic','--no-wake-word',
            '--no-overlay','--no-planner','--no-hyprland-bindings','--fps','15',
            '--timeout',str(LIMIT),'--prompt',PROMPT]
    guard()
    run([*opts,'--print-context'],env=env,timeout=15)
    before=list(events(log))
    if (any(p.poll() is not None for p in children) or len(before)!=1 or
            before[0]['event']!='start' or before[0]['actions']):
        raise RuntimeError('仿真已中止或已被操作，取消连接')
    guard()
    print(f'正在连接，最多 {LIMIT} 秒。关闭 Xephyr 窗口或在终端按 Ctrl+C 可停止。',flush=True)
    with managed(opts,env=env,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT) as client:
        reader=Thread(target=observe,args=(client.stdout,result),daemon=True)
        reader.start()
        try:
            end = time.monotonic()+LIMIT
            next_check = 0.
            while time.monotonic()<end:
                if any(p.poll() is not None for p in children):
                    raise RuntimeError('显示器或仿真退出，已停止客户端')
                if time.monotonic() >= next_check:
                    guard()
                    next_check = time.monotonic()+.5
                rows=list(events(log))
                if (any(e['event']=='success' for e in rows) or client.poll() is not None or
                        any(e['session']!=before[0]['session'] for e in rows)):
                    break
                time.sleep(.1)
        finally:
            result['client_exit_before_cleanup']=client.poll()
    reader.join(3)
    client.stdout.close()
    # Let a release already issued by the model settle after disconnect.
    if not any(e['event']=='success' for e in events(log)):
        time.sleep(1)
    score(result,list(events(log)))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true',help='通过第三方 Freefall 使用登录账号发送仿真画面，消耗额度')
    args=parser.parse_args()
    os.umask(0o077)
    folder=ROOT/'runs'/('skydive-'+time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(2))
    folder.mkdir(parents=True)
    log=folder/'task.jsonl'
    result=dict(mode='live' if args.live else 'local',connected=False,batches=0,
                input_errors=0,placed=False,passed=False)
    print('测试目录',folder,flush=True)
    try:
        with TemporaryDirectory() as temp, ExitStack() as stack:
            tmp=Path(temp)
            env,children,guard=start_lab(stack,tmp,log)
            if args.live:
                image=run([str(ROOT/'prepare-freefall.sh'),'--path'],timeout=200)
                trial(tmp,log,env,children,image,result,guard)
            else:
                run(['xdotool','key','q'],env=env,timeout=3)
                wait_for(lambda:any(e['event']=='command' and abs(e['xyz_m_ypr_deg'][2]-.158)<1e-6
                                    for e in events(log)),children,'检查 Q 键输入',5)
                result['passed']=True
                print('本地显示与按键检查通过，未启动 Freefall。')
    except (OSError, RuntimeError, sp.SubprocessError, KeyboardInterrupt) as exc:
        result['error']=str(exc) or '测试被中断'
        print(result['error'],file=sys.stderr)
    finally:
        (folder/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(result,ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__=='__main__':
    signal.signal(signal.SIGTERM,signal.default_int_handler)
    sys.exit(main())
