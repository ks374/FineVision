# `Saccade_elec_stim_*` 系列范式一览

| 脚本文件 | 一句话说明 |
| --- | --- |
| `Saccade_Elec_stim_Eyelink.py` | 初版 EyeLink 电刺激眼跳任务（非 Intan 刺激后端，默认绿色视觉模拟）。 |
| `Saccade_Elec_stim_Eyelink_Intan.py` | Intan RHS 主任务框架与基础范式，包含 100 ms gap、正负对照及刺激后未眼跳（`nofix_2`）70% 给水逻辑。 |
| `Saccade_Elec_stim_Eyelink_Intan_V2_NegativeControl_Strengthened.py` | 在 Intan 版基础上强化负对照判定的历史版本。 |
| `Saccade_elec_stim_repeat.py` | 针对单个 32 通道 Intan 端口（A/B/C/D），每个通道×电流档位重复 3 次的常规（100 ms gap）刺激眼跳任务。 |
| `Saccade_elec_stim_repeat_vortex.py` | 在 `repeat` 版基础上，每次试次给盯点位置叠加 ±2° 随机 X/Y 抖动并使用屏幕中心红色错误反馈的变体。 |
| `Saccade_elec_stim_20261211_High_cur_test.py` | 针对 VT 97–102 共 6 个指定通道的高电流测试任务，每通道 5 档电流（上限 Emc600mV + 20 µA）× 6 次重复，穿插正负对照比例 1:2。 |
| `Saccade_elec_stim_fixationON_repeat.py` | 12 通道（A4/B4/C2/D2，避开前次 C/D 通道）× 5 档电流 × 7 重复的 Overlap 范式，每 7 个 stim 插 1 个对照（正负 1:1），stim 期间盯点保持 400 ms、判定窗口同步为 400 ms、`nofix_2` 给 60% 水，光电同步方块位于右上角（75% 尺寸与强度）。 |
