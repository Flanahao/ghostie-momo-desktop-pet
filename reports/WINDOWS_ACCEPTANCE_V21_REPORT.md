# Ghostie Momo V2.1 Preview — Windows 实机验收、性能对比与两小时稳定性报告

> **发布定级声明**：依据 [AGENTS.md](../AGENTS.md) 与 [docs/WINDOWS_ACCEPTANCE_V21.md](../docs/WINDOWS_ACCEPTANCE_V21.md)，当前版本为 **V2.1 Preview（经过 Windows 实机 GUI 与两小时连续压测验证的增量升级）**：完整保留原有第一版原画、12 帧光流补间、四种渲染后端、Win32 原生集成与 14 天考研冲刺看板，未替换美术或伪造 `.moc3`。

---

## 1. 测试环境与代码基线

- **基础 V2 Preview Commit**: `6c87c98927448622da87065a3625e887ebc1a2af`（本地及远端标签 `v2.0-preview-baseline`）
- **当前升级分支**: `v2.1-upgrade`（验证后合并至 `main`）
- **操作系统与显示环境**: `Windows-11-10.0.26100-SP0` · 主屏逻辑 `1536×864`（工作区 `1536×816`）· DPI `1.25`（`125%`）· 刷新率 `144.0 Hz`
- **Python / Qt 运行库**: `Python 3.12.7` · `PySide6 6.8.3` · `Pillow 13.0.0` · `numpy 2.5.5` · `PyOpenGL 3.1.10` · `live2d-py 1.1.1`
- **增量安装与修改清单**:
  - 安装工具与校验：`install_v21.py`（通过 dry-run、外部备份 `--backup-dir`、无损 `--rollback` 往返与二次 `--apply` 验证）
  - 入口兼容层：`pet_window.py`（AST 守卫重命名为 `_V21BaseDesktopPetWindow` 并混入 `V21Mixin`）、`state_store.py`（接入原子写入与 `.v21.bak` 坏档恢复）、`daily_plan_dialog.py`（动态同步专注按钮文本与累计学习时长）
  - V2.1 新增模块：`momo_v21/__init__.py`、`momo_v21/behavior.py`、`momo_v21/environment.py`、`momo_v21/focus.py`、`momo_v21/integration.py`、`momo_v21/persistence.py`
  - 验收与压测脚本：`tests/test_v21.py`（38 项）、`tests/test_v21_windows_gui.py`（5 项真实 Qt/Win32 GUI 测试）、`tools/v21_perf_benchmark.py`、`tools/v21_soak_2h.py`
- **视觉检查**: [v2_visual_check.png](v2_visual_check.png) 已确认默认 `v2` 与 `rig` 渲染效果与 V2 Preview 一致，无视觉劣化。

---

## 2. 自动化测试与回归结果

| 检查项目 | 测试范围 | 结果 | 数据产物 |
|---|---|---|---|
| **全量单元测试** (`-m unittest discover -s tests -v`) | V2 基础 `32` 项 + V2.1 升级包 `38` 项 + 真实 Windows PySide6 GUI `5` 项（共 **`75` 项**） | **75/75 PASS** (`0` 跳过) | [test_v21_windows_gui.py](../tests/test_v21_windows_gui.py) |
| **业务与看板回归** (`verify_pet.py`) | 14 天冲刺作息、跨凌晨 03:00、增删改、Markdown 导出、DPI 追踪与渲染基准 (`1.318 ms/frame`) | **ALL_VERIFICATIONS_PASSED** | [preview_plan_ui.png](../assets/preview_plan_ui.png) |
| **离屏渲染基准** (`tools/windows_smoke.py`) | Qt 真实离屏绘制各动作耗时 | **PASS**（`idle` `0.227ms`、`walk` `0.226ms`、`study` `0.375ms`） | [windows_smoke_local.json](windows_smoke_local.json) |
| **Win32 原生集成验收** (`tools/windows_acceptance_suite.py`) | 最小化落体、跨进程 Z-order 遮挡、`WS_EX_NOACTIVATE`/`TRANSPARENT`、任务栏/全屏探测、Live2D OpenGL FBO、Hook 注销 | **WINDOWS_ACCEPTANCE_ALL_PASSED**（12/12 `true`） | [perf_ab_comparison.json](perf_ab_comparison.json) |

---

## 3. V2 Preview vs V2.1 同条件性能 A/B 对比

> 数据直接采自 [perf_v21_comparison.json](perf_v21_comparison.json)（同机 `1536×816` 工作区、`1.25` DPI、`144.0 Hz`）。注：`paint_callback_fps` 为 Qt `paintEvent` 回调采样帧率，**非 ETW DWM Present 硬件帧率**。

| 版本 / 后端 | 场景 (`action`) | `paint_callback_fps` | `mean_paint_ms` | `p95_paint_ms` | 帧间隔均值 (ms) | >20ms 掉帧 | 单核 CPU% | Working Set (MB) | 拖窗掉落 / 延迟 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **V2 Baseline** (`v2`) | `idle` (`4.0s`) | 24.03 | 0.495 | 0.730 | 41.62 | 79 *(~24Hz节能)* | 6.64% | 267.00 | — |
| **V2.1** (`v2`) | `idle` (`4.0s`, 16ms) | 23.08 | 0.336 | 0.581 | 43.33 | 81 *(~24Hz节能)* | 5.08% | **192.15** | — |
| **V2.1** (`v2`) | `idle_eco_24ms` (可选静止节能) | 21.17 | 0.351 | 0.642 | 47.24 | 82 *(~21Hz节能)* | **3.90%** | **192.14** | — |
| **V2.1** (`v2_fullscreen_hidden`) | `hidden_100ms` (全屏隐藏 `3.0s`) | — *(30 ticks)* | — | — | 100.0 *(timer)* | — | **1.04%** | 209.03 | — |
| **V2 Baseline** (`v2`) | `walk` (`interpolated`) | 62.64 | 0.520 | 0.964 | 15.96 | 1 | 7.81% | 262.25 | — |
| **V2.1** (`v2`) | `walk` (`interpolated`) | **62.42** | **0.330** | **0.625** | 16.02 | 1 | **4.30%** | **192.19** | — |
| **V2 Baseline** (`v2`) | `walk_keys` (`keys`) | 62.67 | 0.487 | 0.905 | 15.96 | 0 | 9.77% | 262.30 | — |
| **V2.1** (`v2`) | `walk_keys` (`keys`) | **62.49** | **0.332** | **0.577** | 16.00 | 2 | **8.20%** | **192.20** | — |
| **V2 Baseline** (`v2`) | `window_drag_300px` | 25.16 | 0.480 | 0.737 | 39.74 | 75 | 8.03% | 262.31 | **0 掉落** / `25.25 ms` |
| **V2.1** (`v2`) | `window_drag_300px` | 20.59 | **0.322** | **0.461** | 48.57 | 72 | **6.63%** | **209.04** | **0 掉落** / **`27.24 ms`** |
| **V2 Baseline** (`rig`) | `idle` (`4.0s`) | 62.52 | 1.030 | 1.553 | 16.00 | 0 | 7.03% | 256.94 | — |
| **V2.1** (`rig`) | `idle` (`4.0s`) | **62.45** | **0.943** | **1.444** | 16.01 | **0** | 12.11% | **209.16** | — |
| **V2 Baseline** (`rig`) | `walk` (`4.0s`) | 62.51 | 1.341 | 2.147 | 16.00 | 1 | 16.78% | 262.41 | — |
| **V2.1** (`rig`) | `walk` (`4.0s`) | **62.47** | **1.246** | **2.046** | 16.01 | **0** | 17.57% | **209.16** | — |

---

## 4. 两小时（`7200s`）真实 Windows GUI 稳定性压测实测数据

> 数据来源：[v21_soak_2h.json](v21_soak_2h.json)（执行命令：`.venv\Scripts\python.exe tools\v21_soak_2h.py --seconds 7200`，使用隔离临时数据目录保护真实用户 `data/`，结果：`V21_TWO_HOUR_SOAK_PASSED`，Exit Code `0`）。

- **总运行时长**：`7200.02 s`（整整 120 分钟），分钟级采样 `119` 份
- **内存表现**：起始 `143.34 MB` -> 结束 `159.03 MB`（峰值 `206.27 MB`，2 小时净增 **`+15.69 MB`**，阶段切换后可正常回落，无持续泄漏）
- **CPU 与帧率表现**：全程平均单核 CPU **`4.63%`**，平均绘制回调帧率 `25.94 FPS`
- **异常与桌面安全**：
  - `unhandled_exceptions`: **`[]`**（`0` 次 Python/Qt 未捕获异常）
  - `focus_steal_count`: **`0`**（120 分钟内从未抢占前台窗口焦点）
  - `hooks_remaining_after_cleanup`: **`0`**（退出清理后 WinEventHook 全部释放）
- **业务与依附闭环**：
  - Phase 0 (`0–27 min`)：真实 25 分钟番茄钟完成（`pomo1_completed = true`，`study_minutes = 25`，`affection = 38`），第 5/10/15 分钟中途摸头/投喂/害羞均未中断计时。
  - Phase 1 (`27–55 min`)：`55` 次 `SoakHost` 窗口大跨度移动测试，`window_drop_count = 0`，平均跟随延迟 **`29.72 ms`**。
  - Phase 2 (`55–85 min`)：开启可选静止节能 (`24ms`) 后平均单核 CPU **`3.03%`**。
  - Phase 3 (`85–100 min`)：`rig` 2.5D 渲染 15 分钟均值 `49.38 FPS`（含切换瞬态；第 86–100 分钟稳定 `~62.4 FPS`）、平均单核 CPU `13.13%`、`0` 异常。
  - Phase 4 (`100–105 min`)：`night` / `dnd` 静默模式无打扰。
  - Phase 5 (`105–120 min`)：第二轮专注启动 → 暂停 → 恢复 → 取消不记奖励，全部正常。

*(注：第一轮 2 小时压测曾暴露压测脚本 `tools/v21_soak_2h.py` 将宠物重置到 `SoakHost` 后未先触发 `_v2_follow()` 采集初始矩形就立即 `host.move` 导致 `15` 次测试脚手架顺序掉落；修复该快照顺序并通过 12 次快速往返 0 掉落自检后，完成了上述完整第二轮 `7200.02s` 零失败全量验收。)*

---

## 5. V2.1 专项验收核查（实事求是）

### A. 已在 Windows 实机环境运行验证通过
- [x] **备份与不污染用户数据**：用户 `data/` 已完整备份于仓库外 `d:\AntigravityChat\desktop_pet_data_backup_v21`，实机 `data/` 经对比与备份一致；`.gitignore` 已忽略 `data/`。
- [x] **安装器兼容、备份与回滚往返**：`install_v21.py` dry-run、`--apply`、`--rollback`、再 `--apply` 全程通过。
- [x] **真实 Qt 菜单、看板与独立番茄钟**：托盘/右键 `⏳ 专注状态` / `👻 陪伴模式` / `🌙 静止时进一步节能`、看板按钮文本同步、暂停 10s 剩余时间守恒、专注中摸头/投喂/害羞/下落落地后回到 `study`、全屏静默完成不弹窗且不重复计奖、清理停表与 30s checkpoint 恢复、磁盘写失败回滚重试不重复计数、固定原地不走跑、静默模式抑制主动气泡、`.v21.bak` 损坏恢复与无备份拒绝覆盖全部由真实 PySide6 测试通过。

### B. 明确标注“未测 / 后续阶段未完成项”
- **系统物理睡眠/休眠（OS S3 / Modern Standby）跨睡眠恢复**：本次 2 小时压测使用 `SetThreadExecutionState(ES_SYSTEM_REQUIRED)` 保持系统活跃，**未测**笔记本合盖休眠数小时后的系统单调时钟行为。
- **ETW / WPR 硬件级 DWM Present FPS**：当前报告为 Qt `paintEvent` 采样指标，**未测** WPR/ETW GPU Present 跟踪。
- **异 DPI 双物理屏热插拔与独占全屏 DirectX 游戏**：多屏逻辑在 `test_core.py` / `test_v2_upgrades.py` 通过，但本机仅接入单屏（`1536×864`, DPI `1.25`），**未测**双物理显示器热插拔与独占全屏游戏实况。
- **第三阶段长期美术/骨骼缺口**：仍无正式 Cubism `.cmo3`/`.moc3` 模型导出（无 Cubism Editor），未新增起步/停步/翻页/伸懒腰新原画动作，也未重写脚部 IK 与父子骨骼绑定。

---

## 6. 回退方式

1. **源码一键回退到 V2 Preview**：
   ```powershell
   .\.venv\Scripts\python.exe install_v21.py --repo "D:\AntigravityChat\desktop_pet" --rollback "D:\AntigravityChat\desktop_pet_v21_src_backup"
   ```
   *(若已后续修改过 `pet_window.py` / `state_store.py`，安装器会安全拒绝覆盖；此时可使用 Git：)*
2. **Git 基线回退**：
   - 回到 V2 Preview：`git checkout v2.0-preview-baseline`
   - 回到最初 V1：`git checkout v1.0-baseline`
   - 仅关闭 V2.1 节能或回退视觉后端：在托盘菜单切换 `🎭 渲染引擎 -> V1` 或终端执行 `.\.venv\Scripts\pythonw.exe main.py --backend v1`。
