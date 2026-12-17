"""Choose the host screen once. Only the nested X server is a capture target."""
from dataclasses import dataclass
import os
import re
import subprocess as sp


def query(*cmd, env=None):
    return sp.check_output(cmd, env=env, text=True, timeout=3).strip()


def properties(command, *args):
    return dict(line.split('=', 1) for line in query('xdotool', command, '--shell', *args).splitlines()
                if '=' in line)


@dataclass(frozen=True)
class Screen:
    name: str
    width: int
    height: int
    x: int
    y: int

    def contains(self, x, y, width=1, height=1):
        return (self.x <= x and x + width <= self.x + self.width and
                self.y <= y and y + height <= self.y + self.height)

    def overlaps(self, other):
        return (self.x < other.x + other.width and other.x < self.x + self.width and
                self.y < other.y + other.height and other.y < self.y + self.height)

    def placement(self):
        # Reserve space for the host's panels and window decorations. Keep 16:10.
        units = min(80, (self.width - 48) // 16, (self.height - 96) // 10)
        if units <= 0:
            raise RuntimeError('当前显示器尺寸过小，无法放置仿真窗口')
        w, h = 16 * units, 10 * units
        return w, h, self.x + (self.width - w) // 2, self.y + (self.height - h) // 2


def outputs(env=None):
    # Read active physical connectors, not the combined X11 desktop geometry.
    data = query('xrandr', '--query', '--current', env=env)
    active = re.findall(r'^(\S+) connected (?:primary )?(\d+)x(\d+)([+-]\d+)([+-]\d+)(?=\s|$)',
                        data, re.MULTILINE)
    return [Screen(name, int(w), int(h), int(x), int(y)) for name, w, h, x, y in active]


def check_output(target, active):
    if target not in active or sum(target.overlaps(s) for s in active) != 1:
        raise RuntimeError('所选显示器已变更、镜像或重叠，停止测试')


def current_screen():
    pointer = properties('getmouselocation')
    try:
        x, y, screen = (int(pointer[key]) for key in ('X', 'Y', 'SCREEN'))
    except (KeyError, ValueError) as e:
        raise RuntimeError('无法确定鼠标所在显示器') from e
    # Separate X screens have independent origins. Never guess between roots.
    suffix = os.environ['DISPLAY'].rsplit(':', 1)[-1].partition('.')[2]
    if str(screen) != (suffix or '0'):
        raise RuntimeError('鼠标与当前 X11 桌面属于不同的 X Screen')
    active = outputs()
    matches = [s for s in active if s.contains(x, y)]
    if len(matches) != 1:
        raise RuntimeError('鼠标位置无法唯一确定显示器，请在扩展模式下重试')
    target = matches[0]
    check_output(target, active)
    return target


def check_nested(env, size):
    # Do not pass host connector names or IDs to Freefall.
    nested = env.get('DISPLAY', '')
    host = os.environ.get('DISPLAY', '').rsplit(':', 1)[-1].split('.')[0]
    if not re.fullmatch(r':[0-9]+', nested) or nested[1:] == host:
        raise RuntimeError('禁止连接宿主桌面')
    active = outputs(env)
    if len(active) != 1 or (active[0].width, active[0].height, active[0].x, active[0].y) != (*size, 0, 0):
        raise RuntimeError('Xephyr 必须只包含一个与仿真尺寸一致的输出')


def on_screen(target, window):
    values = properties('getwindowgeometry', window)
    try:
        x, y, w, h = (int(values[key]) for key in ('X', 'Y', 'WIDTH', 'HEIGHT'))
    except (KeyError, ValueError) as e:
        raise RuntimeError('无法确认仿真窗口位置') from e
    return (w, h) == target.placement()[:2] and target.contains(x, y, w, h)


def move_to_screen(target, window):
    _, _, x, y = target.placement()
    query('xdotool', 'windowmove', '--', window, str(x), str(y))


def guard(target, window):
    check_output(target, outputs())
    if not on_screen(target, window):
        raise RuntimeError('仿真窗口已移出启动时的显示器，停止测试')
