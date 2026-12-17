# 复核记录与运行仿真

[返回测试结果](README.md) · [原局事件](results/2026-12-17/task.jsonl) · [交互复盘](results/2026-12-17/review/report.html)

## 实验设置

- Ubuntu 22.04 x86_64，X11 扩展双屏，在鼠标所在屏幕上创建 1280 × 800 的 Xephyr 窗口。
- MuJoCo 3.11.0，物理频率 240 Hz。UR5e 搭配自定义平行夹爪，夹持靠指垫与工件的摩擦接触。工件尺寸 120 × 42 × 50 mm，评分区 154 × 74 mm。
- `--fast --seed 0`，主视角为透视相机，面板包含 288 × 216 的手腕相机、夹爪状态、角度和高度。
- [Freefall v0.11.1](https://github.com/colonelpanic8/freefall/releases/tag/v0.11.1) 请求 15 FPS，连接和操作限时 120 秒。麦克风、系统音频、唤醒词、叠加层和额外规划器均关闭。
- [提示词和会话设置](skydive.py)给出任务、按键、建议的抓取与搬运高度。模型通过画面观察场景，提示词未提供平面坐标、动作序列或演示轨迹。

## 安装仿真依赖

以下命令在仓库根目录执行。建议使用 Python 3.10。离屏渲染需要 EGL，增强渲染需要 OpenGL 3.3。

```bash
sudo apt-get install python3-venv python3-dev build-essential pkg-config libcairo2-dev \
  libegl1 libgl1 libgl1-mesa-dri fonts-noto-cjk ffmpeg
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
```

模型、网格和五张纹理由 robosuite 1.4.0 提供，见[第三方许可](ROBOSUITE-LICENSE.txt)。代码从 Python 包目录读取资源。也可设置 `UR5E_ASSETS` 指向 `robosuite/models/assets/robots/ur5e`，保留同一资源树中的 `textures` 目录。

## 离线验证

```bash
./verify.sh
```

脚本先校验存档哈希，再运行单元测试，最后按原局时序重建并与归档的 `check.json` 比对。覆盖夹爪接触、末端姿态、12 个任务布局、双视角、按键、选屏和会话计分。无需登录或连接 Skydive。

- 只做物理复算可运行 `python3 -B results/2026-12-17/review/reconstruct.py`。原局应匹配 57 条记录，三组结果依次为未通过、通过、通过。脚本对浮点数逐项精确比较，不同版本、架构或数学库可能导致差异。保留 Python 断言，勿启用 `-O`。
- 如需重新渲染，给重建命令加 `--video`。这会用 FFmpeg 覆盖本地 `review/reconstruction.mp4`。归档视频为 24 FPS 的离线渲染，不能用来测量联网帧率或延迟。
- `task.jsonl` 在启动、动作计数或关键判定变化时采样。`session` 是本地的纳秒时间戳。`part_m` 与末端目标的平移单位是米，旋转单位是度。`batches` 统计客户端的消息批数，`actions` 统计仿真操作次数，两者没有一一对应关系。

### 离屏性能参考

下表是同一环境中单独进行的离屏基准。每帧包含 4 个物理步和双视角渲染，预热 15 帧后统计 125 帧，分辨率为 1280 × 800。计时范围不含桌面采集、网络和模型推理。

| 模式 | 平均 FPS | 第 95 百分位帧耗时 | 本地复测 |
| --- | ---: | ---: | --- |
| [标准](benchmarks/ur5e-benchmark.json) | 32.7 | 32.69 ms | `./run.sh --benchmark` |
| [快速](benchmarks/ur5e-fast.json) | 55.3 | 19.67 ms | `./run.sh --fast --benchmark` |

## 手动体验

在图形桌面运行 `./run.sh --fast --seed 0`。两个相机画面仅供观察，点击画面不会移动机械臂。达到成功条件后仍能操作，首次成功会被保留。

| 按键 | 动作 |
| --- | --- |
| W / S，A / D | 向远处 / 近处，向左 / 右，短按 10 mm |
| Q / E | 下降 / 抬升，短按 5 mm |
| Shift + 移动键 | 短按微调 1 mm |
| Z / X | 偏航 −15° / +15° |
| I / K，J / L | 俯仰、横滚，每次 5° |
| C，空格 | 恢复水平，开合夹爪 |
| F，R，N | 全屏、复位、换局 |

## 检查显示与按键

```bash
sudo apt-get install xserver-xephyr x11-utils x11-xserver-utils xauth xdotool curl
./skydive.py
```

双屏使用扩展模式，回车前把鼠标放到目标屏幕上。启动器先定位空白 Xephyr 窗口，再在其中启动仿真。它只选屏一次，后续移动鼠标不会换屏。镜像、跨屏、断开或选中屏幕几何变化会触发停止。默认模式只在独立窗口发送一次 Q，检查目标高度是否从 163 mm 降到 158 mm，不启动 Freefall。

## 可选的联网测试

**仅在信任第三方客户端、已登录且账号可使用 Skydive 时执行。** 联网模式使用本机账号，向服务发送独立显示器的画面，允许远程键鼠输入并消耗额度。Xephyr 将采集和输入指向嵌套显示器，客户端进程仍具有当前 Linux 用户的权限。

```bash
./skydive.py --live
```

首次运行会下载 Freefall AppImage，按[脚本中固定的 SHA-256](prepare-freefall.sh) 校验后在临时目录解包。保持窗口在所选屏幕内，测试期间避免手动发送动作。关闭 Xephyr 或在终端按 Ctrl+C 可停止。

每次运行在 `runs/skydive-*/` 保存 `result.json`，仿真启动后还会写入 `task.jsonl`。启动器不归档屏幕视频、客户端原始输出或登录凭据。联网通过要求会话建立、收到操作消息、仿真收到动作，并在同一局内触发放置成功。复位或换局会使这轮成绩无效。

本次终端出现了 `xrandr` 的 gamma 警告和 GLFW 全屏窗口最小化警告，随后仍能建立会话并操作。判断落点可直接查阅仿真事件与[评分代码](ur5lab/control.py)。
