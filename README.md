# 👻 Ghostie Momo 桌宠（V2.1 · 智能陪伴与 14 天考研冲刺看板）

一款基于 **Python 3.12 + PySide6 + Win32 原生集成 + Live2D/2.5D 运动曲线** 开发的透明桌面陪伴宠物：**Ghostie Momo（幽灵斗篷团子）**。

![V2 形象与动作预览](reports/v2_visual_check.png)

## ✨ V2.1 与 V2 核心特性

1. **连续动画与统一第一版幽灵斗篷造型（保留 V2 默认渲染与 4 种后端）**
   - 完整保留第一版 `0-0` 幽灵兜帽萌系形象、12 帧光流补间及四种渲染后端切换（托盘 `🎭 渲染引擎` 或 `--backend`）：
     - `v2`（默认）：V2 连续帧动画与自适应呼吸（空闲 `~23 FPS` 仅 `~5.1%` CPU，行走 `~62.4 FPS`）
     - `rig`：28 层分拆底漆 `Momo_rig_ready_v2.psd` + 15 组 Cubism `.motion3.json` 实时参数化 2.5D 引擎（`~62.5 FPS`）
     - `v1`：V1 经典 4 帧渲染回退
     - `live2d`：`live2d-py 1.1.1` OpenGL 3.3 FBO 正式模型加载通道（等待 Cubism Editor 导出 `.moc3` 后通过 `--live2d-model` 接入）
2. **V2.1 智能陪伴、独立专注计时与原子存储（`momo_v21/`）**
   - **独立单调时钟番茄钟**：支持开始 / 暂停 / 恢复 / 取消，隐藏或全屏期间照常计时，结束一次性写入 `+25` 学习分钟与 `+5` 好感度；专注中摸头、投喂、害羞、拖拽下落不会取消计时，结束后自动回到看书状态。
   - **五种陪伴模式 + 本地效用决策**：托盘/右键可选「日常陪伴 / 专注陪伴 / 休闲探索 / 深夜陪伴 / 勿扰模式」及「🌙 静止时进一步节能（24ms）」；结合精力/好奇/舒适需求与 `GetLastInputInfo` 键鼠空闲时长（仅读时间戳），夜间、勿扰与专注期间不弹主动打扰气泡。
   - **原子持久化与损坏恢复（`momo_v21/persistence.py`）**：`daily_plans.json`、`pet_profile.json` 与 `daily_plans.md` 均采用 `mkstemp + fsync + os.replace` 原子写入，自动维护 `.v21.bak` 快照并在坏档时安全恢复、无备份时拒绝覆盖。
3. **Windows 原生桌面融合 & 14 天考研冲刺看板**
   - `SetWinEventHook` + DWM bounds 跟随、`Per-Monitor DPI Awareness V2`、跨进程 Z-order 遮挡裁剪、`WS_EX_NOACTIVATE` 防抢焦点及解耦鼠标穿透；300px 拖窗零掉落（平均延迟 `27.24 ms`）。
   - 左键点击桌宠或快捷方式即可呼出 **14 天考研冲刺「每日计划看板」**（支持 `00:00–02:59` 跨零点归属、批量导入、模板保存、Markdown 导出与动态专注状态按钮）。

## 🚀 快速开始

```powershell
# 1. 创建虚拟环境并安装依赖
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt

# 2. 启动桌宠（推荐无控制台窗口启动）
.venv\Scripts\pythonw.exe main.py --perf

# 3. 可选参数（切换后端或步态模式）
.venv\Scripts\python.exe main.py --backend rig --perf
.venv\Scripts\python.exe main.py --walk keys

# 4. 生成桌面 / 开始菜单 / 任务栏快捷方式
.venv\Scripts\python.exe create_shortcuts.py
```

或直接运行根目录启动器：`启动桌宠.vbs`、`启动桌宠.bat`、`start_v2.ps1`、`START_V2.bat`。

## 🧪 测试与验收报告

```powershell
# 全部单元测试（共 75 项：V2 32 项 + V2.1 38 项 + 真实 Windows PySide6 GUI 5 项）
.venv\Scripts\python.exe -m unittest discover -s tests -v

# 计划系统、DPI 与渲染基准回归
.venv\Scripts\python.exe verify_pet.py

# Windows 原生桌面融合验收 & V2.1 性能对比 & 两小时稳定性压测
.venv\Scripts\python.exe tools\windows_acceptance_suite.py
.venv\Scripts\python.exe tools\v21_perf_benchmark.py
.venv\Scripts\python.exe tools\v21_soak_2h.py --seconds 7200
```

- **V2.1 实机验收与两小时压测报告**：[WINDOWS_ACCEPTANCE_V21_REPORT.md](reports/WINDOWS_ACCEPTANCE_V21_REPORT.md)（[v21_soak_2h.json](reports/v21_soak_2h.json) / [perf_v21_comparison.json](reports/perf_v21_comparison.json)）
- **V2 Preview 早期基线报告**：[WINDOWS_ACCEPTANCE_REPORT.md](reports/WINDOWS_ACCEPTANCE_REPORT.md)

## ⏪ 回退说明

- Git 基线标签：`v2.0-preview-baseline`（V2 Preview 合并前版本）、`v1.0-baseline`（原始 V1 版本）
- 安装器源码回退：使用 `install_v21.py --repo <仓库路径> --rollback <外部备份目录>` 可在不回滚学习数据的情况下恢复 V2 入口文件。
