# Skydive 在 Linux 上操作 UR5e

**一次基于视频和键盘的 MuJoCo 抓放测试** · 2026 年 12 月 17 日 · Ubuntu 22.04 / X11

Skydive 通过第三方客户端 Freefall 建立了会话。它夹起橙色工件，转到目标方向，移到绿框上方并松开。**这局未通过。** 工件落稳后，最远一角越过判定边界 **0.621 mm**，偏航误差只有 **0.0365°**。

[![日志重建第 46.50 秒，UR5e 正将工件移向目标，右侧为手腕相机](results/2026-12-17/review/frame.jpg)](https://github.com/Zeric-W/skydive-linux-ur5e/raw/refs/heads/main/results/2026-12-17/review/reconstruction.mp4)

[下载重建视频 · 53 秒](https://github.com/Zeric-W/skydive-linux-ur5e/raw/refs/heads/main/results/2026-12-17/review/reconstruction.mp4)　·　[原始结果](results/2026-12-17/result.json)　·　[57 条仿真事件](results/2026-12-17/task.jsonl)　·　[离线复算数据](results/2026-12-17/review/check.json)　·　[运行指南](RUNNING.md)

> 本次没有录屏。图和视频来自日志重建，保留了原局未通过的结果。下载仓库后，用浏览器打开 [交互复盘](results/2026-12-17/review/report.html)，可以切换三种落点，放大边角并从最后一次下降前开始看回放。

## 这局做到了哪一步

| 阶段 | 观测结果 |
| --- | --- |
| 连接和控制 | 会话已建立，收到 62 批操作消息。仿真记录 55 次操作，客户端报告的输入错误为 0 |
| 抓取 | 35.15 s 发出闭爪指令，37.18 s 触发抬起事件。采样到的工件中心最高为 105.67 mm |
| 旋转和释放 | 目标角度 −45°，末次采样角度 −44.9635°。51.96 s 发出松爪指令时，工件中心高 24.66 mm |
| 放置判定 | 末次采样夹爪已张开至 94 mm，未触发 `success`。原始结果为 `lifted=true`、`placed=false`、`passed=false` |

表中时间从仿真开始计算。客户端退出码为 0，任务成绩由[仿真判定器](ur5lab/control.py)和[会话检查](skydive.py)共同决定。这是一次联网测试，无法据此估计成功率。

## 为什么看起来已经放好了

评分检查工件实体的全部投影。把坐标轴转到与目标框平行后，短边方向的允许范围是中心线两侧各 37 mm。末次采样时，工件中心偏了 16.583 mm，实体在这个方向的投影半宽为 21.038 mm。两者相加是 **37.621 mm**。长边方向仍有 7.071 mm 余量。

![按目标坐标绘制的落点，左下角放大后显示工件越过绿色边界 0.621 毫米](results/2026-12-17/review/clearance.svg)

判定要求全部条件连续满足 0.45 秒。重建到最后一条记录时，除完全入框外的条件已连续满足约 1.04 秒，所有条件同时成立的时长为 0 秒。

### 最后一次下降前微调 1 mm 会怎样

| 离线重建 | 工作台坐标下增加的操作 | 短边余量 | 判定 |
| --- | --- | ---: | --- |
| 按原局重建 | 无 | −0.621 mm | 未通过 |
| 对照一 | `Shift + D` 向右 1 mm | +0.086 mm | 通过 |
| 对照二 | `Shift + D` 向右、`Shift + W` 向远处各 1 mm | +0.817 mm | 通过 |

[重建脚本](results/2026-12-17/review/reconstruct.py)根据目标位姿和观测值推断按键时序，逐一匹配了原局 **57/57** 个采样点的目标位姿、夹爪开度、工件位置和偏航。采样点之间的轨迹来自物理模拟，具体按键时长可能有多种解。两次对照使用相同评分阈值，均未连接 Skydive。

## 如何复核

只查看报告或核对文件完整性，无需安装仿真环境。

```bash
git clone https://github.com/Zeric-W/skydive-linux-ur5e.git
cd skydive-linux-ur5e
(cd results/2026-12-17 && sha256sum -c SHA256SUMS)
xdg-open results/2026-12-17/review/report.html
```

按[运行指南](RUNNING.md)安装依赖后，`./verify.sh` 会运行 22 项离线测试、重建原局并校验两组对照。`./run.sh --fast` 可手动操作，`./skydive.py` 只做本地选屏和按键检查。联网需显式加 `--live`，会使用已登录账号、发送仿真画面并消耗额度。
