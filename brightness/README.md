# FineVision 亮度判别实验

从项目根目录运行。Python 3.10+。自动模拟和离线学习只用标准库。操作员窗口需要 Tk，鼠标模式需要 PsychoPy。实验台模式还需要实验室的 SR Research EyeLink Developers Kit、与 Python 版本匹配的 PyLink，以及 SR Research PsychoPy 示例自带的 EyeLinkCoreGraphicsPsychoPy.py。将后者放在 Python 可导入的位置。[PsychoPy Window 接口](https://psychopy.org/api/visual/window.html) · [SR Research PyLink 示例与安装](https://www.sr-research.com/support/thread-48.html)

## 运行

自动模拟一轮。换一个 --point 即可运行另一个点位。

    python -m brightness.run --mode sim --point P1 --seed 42

实时看操作员面板。先在一个终端打开面板，再在另一终端启动实验。

    python -m brightness.monitor --file preview-p1.json
    python -m brightness.run --mode sim --point P1 --seed 42 --pace 1 --monitor-file preview-p1.json

鼠标模式走与真机共用的注视与判定流程。鼠标移到中心停留，再移向左或右刺激并停留。Esc 结束。操作员窗口应放在操作者屏幕上。

    python -m brightness.run --mode mouse --monitor-file preview-p1.json

## 协议与计算

- 一个运行目录对应一个点位的一轮判别。开场从 10、20、…、80 均匀抽取隐藏测试亮度 T，全轮固定。被试窗口只有注视点和刺激，操作员窗口显示凝视、参考序列、后验与信息增益。隐藏数值保存在会话日志里。
- 中心注视达到门限后呈现一对刺激。左右 Choice 由对应区域内的连续有效凝视判定。测试侧每轮先安排为左三次、右三次，再打乱顺序。默认中心保持 300 ms、Choice 保持 200 ms、允许样本间隔 75 ms，均可通过命令行调整。坏样本、离开区域或超过样本间隔会重置停留。同一个 tracker 时间戳只用于一次累积。当前实现每个显示帧读取最新样本，完整眼动序列由 EyeLink EDF 记录。
- 每轮最多六个尝试。中心超时占一次尝试，尚未呈现的参考可以再次被选。Choice 超时占一次尝试，已呈现的参考从候选中移除。两种超时都保留原后验。结果报告完整后验与并列 MAP 亮度；六次比较结束不代表收敛。
- 每个尝试在已安排的测试侧下，对剩余参考候选 10、20、…、90 计算期望信息增益。对候选 r 取 q(T)=P(选择测试｜T,r,测试侧)，增益为 H(Σp(T)q(T)) − Σp(T)H(q(T))，单位 bits。取增益最大的参考，精确并列时取较低亮度。选择测试后用 q 更新后验，选择参考后用 1−q 更新。真实隐藏值只进入刺激准备、私有日志和自动模拟的观察者。
- 历史模型按 scope、点位和测试侧区分。用亮度点对的二维高斯权重平滑历史选择率，并使用平滑先验做稀疏区域收缩。固定一维（例如 T=50 且测试在左）即可取 q(50,r,L) 的平滑曲线，历史数据允许局部非单调。默认带宽 12 个亮度单位，先验权重 2；边缘和稀疏区域可能主要由先验决定。正式使用前按实验协议评估覆盖率和留出数据拟合效果。
- 每次尝试开始前和结束后，原子更新该运行目录的 session.json。文件包含未完成尝试、已完成尝试、选择、时间、后验变化、各候选增益、最终 MAP、配置及实际使用的模型快照与 SHA-256。软件计时使用本机单调时钟，眼动样本时间使用 tracker 时钟，两者分别保存。强制结束时，最后一次已开始但未提交的尝试会留在 active。每个真实会话独立生成 gaze.edf（使用内置光学适配器时）。

## 离线点对学习

scope 应标识同一个体、刺激类型、显示标定与任务条件，point 标识相同目标点位。旧 FineVision 训练数据先转成一个 JSON 数组，每条是一次有效选择。亮度必须采用此实验同一标定和网格，test_side 表示测试刺激在哪一侧，choice 表示实际选择的侧。建议为每条旧记录提供稳定的唯一 id，以便合并时去重。

    [
      {"id":"legacy-001","scope":"M01-optical-v1","point":"P1","mode":"real",
       "test":40,"reference":50,"test_side":"L","choice":"R"}
    ]

将旧记录和任意数量的正式运行日志交给同一命令。正式日志用已知的隐藏值标注点对，仅吸收有效 Choice；没有真值的光幻视匹配记录需要另外定义学习标签。模拟和鼠标记录默认排除。--include-sim 可用于演示，含模拟数据的模型无法用于正式模式。模型输出路径必须是新文件。非 Windows 系统需使用支持硬链接的文件系统。

    python -m brightness.learn --scope M01-optical-v1 --point P1 --out model-v2.json legacy-pairs.json path/to/session.json

模型只在开场载入一次。更换模型的生效点是下一轮启动。离线程序不会修改原始数据。

## EyeLink 与实验台接入

内置 brightness.eyelink:OpticalRig 是**已知亮度光学对照**适配器。它从真实 EyeLink 采样，在 PsychoPy 中呈现两块灰度刺激，并保存 EDF。它没有光幻视刺激或奖励控制。真机、PsychoPy 渲染时序和旧 FineVision 代码兼容性尚未现场验证。项目镜像的 sources/ 没有原代码或手绘图，当前实现依据对话中的文字需求建立接口。

现场新建 site.json，填入以下字段。坐标均为 PsychoPy 窗口中心像素，x 向右，y 向上。旧代码使用屏幕左上角为原点时，转换为 (x−宽/2, 高/2−y)。开启显示缩放时核对窗口和 framebuffer 像素一致。

| 字段 | 含义 |
| --- | --- |
| size_px, screen, monitor | 刺激屏实际分辨率、PsychoPy 屏幕编号、Monitor Center 标定名 |
| left_xy, right_xy | 左右 Choice 区中心，各为 [x,y] |
| fix_radius_px, choice_radius_px | 中心及左右凝视判定半径 |
| background_rgb, patch_radius_px | PsychoPy rgb 背景三元组与光学刺激半径 |
| eyelink_host, eye | EyeLink Host 地址、已校准的 left 或 right |
| gray_rgb | 键为字符串 "10" 到 "90"（步长 10），值为实际测量后确认的 PsychoPy rgb 灰度驱动 [-1,1] |

亮度级是实验编码，需由实验台标定映射到物理亮度。使用光度计确认最终画面、背景及 LUT/Monitor 校正组合。[PsychoPy Monitor Center](https://devdocs.psychopy.org/general/monitors.html)

    python -m brightness.run --mode real --rig brightness.eyelink:OpticalRig --config site.json --model model-v2.json --scope M01-optical-v1 --point P1 --monitor-file preview-p1.json

真实光幻视实验用 --rig finevision_adapter:make_rig 替换光学适配器。工厂签名和职责如下，现有 FineVision 已管理 tracker 时，应复用它的连接和记录生命周期。站点配置会写入会话日志，请避免在其中放入凭证。

| 接口 | 职责 |
| --- | --- |
| make_rig(win, layout, config, output, *, scope, point) | 返回上下文管理器。进入时完成校准、漂移检查或现场已有流程，并开始记录；退出时安全关断、停止记录、保存 EDF 或原始数据。 |
| sample() | 返回 brightness.core.Sample(timestamp, x, y) 或 None。时间单位秒且每个新样本递增，坐标为窗口中心像素。眨眼或无效样本返回 None，断连或记录故障抛出异常。 |
| prepare(trial, hidden) | 在呈现前准备点位、参考、测试侧和隐藏档位。刺激装置的条件到输出映射由本地接口定义。 |
| draw_pair() | 绘制参考、所需可见 Choice 标记和可见测试刺激。每个 Choice 帧都调用。 |
| pair_on() | 首个 Choice 帧翻转时调用，可接本地已验证的触发接口。回调需短且有界，现场用光电二极管或硬件记录核对时序。 |
| safe_off() | 立即停止刺激，可重复调用。超时、退出和异常均进入清理路径。外部装置自身仍需具备限时关断。 |
| marker(message) | 将事件写入 EyeLink 或本地采集时间线。 |
| reward(trial, choice) | Choice 记录落盘后调用，按已确定的强化规则接入。 |

固定视野位置的光幻视点如果无法与参考交换左右位置，应在实验协议中明确刺激与报告 AOI 的映射，按同一协议采集训练数据并建立模型。当前控制器将 test_side 定义为报告“测试更亮”的 Choice 侧，内置光学适配器将其同时用作呈现侧。若站点使用固定位置、序贯呈现或不同的反应映射，需按该协议实现刺激与报告时序，并重新标定凝视区域和模型。数字 10–80 不直接代表电流或其他设备剂量。

现场联调时核对左、右和中心 gaze，实际画面与显示标定，EDF 内的事件对齐，丢样与断连行为，以及 Esc、超时和异常时的刺激关断。操作员面板读取本地预览文件。每次运行使用新的预览文件名，数据以 session.json 和 EDF 为准。

## 自检

    python -B -m unittest discover -s brightness

